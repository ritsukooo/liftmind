"""학생 MLP 데이터 생성: 교사 Rollout(K=16, H=90)이 운행하며 결정마다 (특징, 교사 선택, ETA 선택, 비용, 분류)를 기록.

  python scripts/mlp_data.py train   # 학습 시드 0-4 x 12셀
  python scripts/mlp_data.py val     # mlp_val 20000-20004 x 12셀 (교사 라벨 일치도 측정용)
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lmsim.cells import load_calibration, load_eta_w, rate_for, trained_cells  # noqa: E402
from lmsim.rollout import Rollout                                         # noqa: E402
from lmsim.scenario import derive_rng, generate                           # noqa: E402
from lmsim.sim import Simulator                                           # noqa: E402
from lmsim.student_features import FEATURE_DIM, features                  # noqa: E402

K, H, WORKERS = 16, 90.0, 10
SPLITS = {"train": ("train", range(0, 5)), "val": ("mlp_val", range(20000, 20005)),
          # 2차 (2026-11-09): 학습 시드 추가분, 새 검증 시드
          "train_5_19": ("train", range(5, 20)), "val2": ("mlp_val", range(20010, 20015))}
OUTDIR = os.path.join(ROOT, "results", "mlp")


class Recorder:
    """교사에게 결정을 맡기고, 결정 직전 관측 특징을 기록 (특징은 관측만 사용)."""
    name = "teacher_recorder"

    def __init__(self, teacher):
        self.teacher, self.rows = teacher, []

    def reset(self):
        self.teacher.reset()
        self.rows = []

    def assign(self, obs):
        x = features(obs)
        assert len(x) == FEATURE_DIM
        k = self.teacher.assign(obs)
        t, eta, choice, cs, cat, _ = self.teacher.log[-1]
        self.rows.append({"x": x, "y": choice, "eta": eta, "cost": list(cs), "cat": cat})
        return k


def work(task):
    split, pat, rho, seed = task
    calib, w = load_calibration(), load_eta_w()
    sc = generate(pat, rate_for(pat, rho, calib), seed, split)
    teacher = Rollout(K=K, H=H, base_w=w, seed=derive_rng("teacher-seed", pat, rho, seed).randrange(2 ** 31))
    rec = Recorder(teacher)
    r = Simulator(sc, rec).run()
    return {"pattern": pat, "rho": rho, "seed": seed, "digest": r.scenario_digest,
            "mean_wait": r.metrics["mean_wait"], "rows": rec.rows}


def main():
    which = sys.argv[1]
    split, seeds = SPLITS[which]
    out = os.path.join(OUTDIR, f"data_{which}.jsonl")
    if os.path.exists(out):
        sys.exit(f"{out} exists")
    os.makedirs(OUTDIR, exist_ok=True)
    tasks = [(split, p, r, s) for p, r in trained_cells() for s in seeds]
    t0 = time.perf_counter()
    n = 0
    with mp.Pool(WORKERS) as pool, open(out, "w", encoding="utf-8") as f:
        for ep in pool.imap_unordered(work, tasks, chunksize=1):
            for row in ep["rows"]:
                row.update(pattern=ep["pattern"], rho=ep["rho"], seed=ep["seed"])
                f.write(json.dumps(row) + "\n")
                n += 1
    wall = time.perf_counter() - t0
    print(f"{which}: {len(tasks)} episodes, {n} decisions, dim {FEATURE_DIM}, {wall:.0f}s wall ({WORKERS} workers)")
    with open(os.path.join(OUTDIR, f"data_{which}.cost.json"), "w", encoding="utf-8") as f:
        json.dump({"episodes": len(tasks), "decisions": n, "wall_s": wall, "workers": WORKERS}, f)


if __name__ == "__main__":
    main()
