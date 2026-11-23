"""학생 MLP 2차: 학습 시드 0-19. 사전 등록: docs/experiment_log.md '학생 MLP 2차'.

  .venv\\Scripts\\python.exe scripts/mlp_eval2.py train     # 학습 + 검증 시드 20010-20014로 변형 선택
  .venv\\Scripts\\python.exe scripts/mlp_eval2.py compare   # 비교 시드 30010-30019, 1회
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import statistics
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import mlp_eval as E                                                      # noqa: E402
from lmsim import config as C                                             # noqa: E402
from lmsim.cells import load_calibration, load_eta_w, rate_for, trained_cells  # noqa: E402
from lmsim.mlp import MLP, StudentPolicy, resolve_result_path, to_result_relpath  # noqa: E402
from lmsim.policies import ETA                                            # noqa: E402
from lmsim.rollout import Rollout                                         # noqa: E402
from lmsim.scenario import derive_rng, generate                           # noqa: E402
from lmsim.sim import Simulator                                           # noqa: E402
from lmsim.student_features import FEATURE_DIM                            # noqa: E402

D1 = os.path.join(ROOT, "results", "mlp")
D2 = os.path.join(ROOT, "results", "mlp_v2")
VAL_SEEDS = range(20010, 20015)
CMP_SEEDS = range(30010, 30020)
V1_MODEL = os.path.join(D1, "student_a.json")
WORKERS = 10


def load(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f]


def task(t):
    pol_name, model_path, pat, rho, seed, split = t
    calib, w = load_calibration(), load_eta_w()
    sc = generate(pat, rate_for(pat, rho, calib), seed, split)
    rows = []
    if pol_name == "ETA":
        pol = ETA(w)
    elif pol_name == "teacher":
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        from mlp_data import Recorder
        pol = Recorder(Rollout(K=16, H=90.0, base_w=w,
                               seed=derive_rng("teacher-seed", pat, rho, seed).randrange(2 ** 31)))
    else:
        pol = StudentPolicy(MLP.load(model_path))
    r = Simulator(sc, pol).run()
    if pol_name == "teacher":
        rows = pol.rows
    return {"policy": pol_name, "pattern": pat, "rho": rho, "seed": seed, "digest": r.scenario_digest,
            "mean_wait": r.metrics["mean_wait"], "p95": r.metrics["p95_wait"], "ride": r.metrics["mean_ride"],
            "gt60": r.metrics["frac_wait_gt60"], "unfinished": r.unfinished, "policy_s": r.policy_s,
            "n_dec": r.n_decisions, "wall_s": r.wall_s, "rows": rows}


def pool_run(tasks):
    with mp.Pool(WORKERS) as p:
        return p.map(task, tasks, chunksize=1)


def train():
    out_path = os.path.join(D2, "selection.json")
    if os.path.exists(out_path):
        sys.exit("selection exists")
    os.makedirs(D2, exist_ok=True)
    tr = load(os.path.join(D1, "data_train.jsonl")) + load(os.path.join(D1, "data_train_5_19.jsonl"))
    va = load(os.path.join(D1, "data_val2.jsonl"))
    assert sorted({r["seed"] for r in tr}) == list(range(20))
    assert sorted({r["seed"] for r in va}) == list(VAL_SEEDS)
    Xv = np.array([r["x"] for r in va])
    tv = np.array([1.0 if r["y"] == 0 else 0.0 for r in va])
    out = {"n_train": len(tr), "n_val": len(va), "variants": {},
           "v1_val2_imitation": E.imitation(MLP.load(V1_MODEL), va)}
    for name, weighted in (("a", False), ("b", True)):
        X, t, w = E.to_xy(tr, augment=True, weighted=weighted)
        m = MLP((FEATURE_DIM, 32, 16, 1), seed=0)
        t0 = time.perf_counter()
        m.fit(X, t, w, epochs=30, X_val=Xv, t_val=tv)
        path = os.path.join(D2, f"student_{name}.json")
        m.save(path)
        out["variants"][name] = {"train_s": time.perf_counter() - t0, "val_imitation": E.imitation(m, va),
                                 "path": to_result_relpath(path)}         # 저장소 기준 상대 경로로 기록
        print(f"v2 variant {name}: train {out['variants'][name]['train_s']:.1f}s  {out['variants'][name]['val_imitation']}")
    print(f"v1 model on new val data: {out['v1_val2_imitation']}")
    tasks = [("ETA", None, p, r, s, "mlp_val") for p, r in trained_cells() for s in VAL_SEEDS]
    tasks += [(f"student_{n}", resolve_result_path(out["variants"][n]["path"]), p, r, s, "mlp_val")
              for n in ("a", "b") for p, r in trained_cells() for s in VAL_SEEDS]
    res = pool_run(tasks)
    m_eta = E.agg(res, "ETA", "mean_wait")
    for n in ("a", "b"):
        mw = E.agg(res, f"student_{n}", "mean_wait")
        out["variants"][n]["val_sim"] = {"mean_wait": mw, "eta": m_eta, "improvement": 1 - mw / m_eta}
        print(f"v2 variant {n}: val sim {mw:.3f} vs ETA {m_eta:.3f} -> {100 * (1 - mw / m_eta):+.2f}%")
    wa, wb = (out["variants"][k]["val_sim"]["mean_wait"] for k in ("a", "b"))
    out["selected"] = "b" if wb < wa * (1 - 0.005) else "a"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"selected v2 variant: {out['selected']}")


def compare():
    out_path = os.path.join(D2, "compare.json")
    if os.path.exists(out_path):
        sys.exit("compare already done (1회만)")
    with open(os.path.join(D2, "selection.json"), encoding="utf-8") as f:
        sel = json.load(f)
    v2 = resolve_result_path(sel["variants"][sel["selected"]]["path"])
    models = {"student_v1": V1_MODEL, "student_v2": v2}
    tasks = [("teacher", None, p, r, s, "mlp_cmp") for p, r in trained_cells() for s in CMP_SEEDS]
    tasks += [(k, v, p, r, s, "mlp_cmp") for k, v in models.items() for p, r in trained_cells() for s in CMP_SEEDS]
    tasks += [("ETA", None, p, r, s, "mlp_cmp") for p, r in trained_cells() for s in CMP_SEEDS]
    t0 = time.perf_counter()
    res = pool_run(tasks)
    wall = time.perf_counter() - t0
    pols = ("ETA", "teacher", "student_v1", "student_v2")
    for c in trained_cells():
        ds = [[x["digest"] for x in sorted((x for x in res if x["policy"] == pol and (x["pattern"], x["rho"]) == c),
                                           key=lambda x: x["seed"])] for pol in pols]
        assert all(d == ds[0] for d in ds)
    rows = [row for x in res if x["policy"] == "teacher" for row in x["rows"]]
    e = {k: E.agg(res, "ETA", k) for k in ("mean_wait", "p95", "ride", "gt60")}
    summ = {"ETA": e, "wall_s": wall, "teacher_decisions_recorded": len(rows)}
    summ["ETA"]["ms_per_decision"] = 1000 * sum(x["policy_s"] for x in res if x["policy"] == "ETA") / \
        sum(x["n_dec"] for x in res if x["policy"] == "ETA")
    for pol in pols[1:]:
        s = {k: E.agg(res, pol, k) for k in ("mean_wait", "p95", "ride", "gt60")}
        s["improvement"] = 1 - s["mean_wait"] / e["mean_wait"]
        s["ci95"] = E.boot(res, pol, "ETA")
        s["p95_change"] = s["p95"] / e["p95"] - 1
        s["ride_change"] = s["ride"] / e["ride"] - 1
        s["ms_per_decision"] = 1000 * sum(x["policy_s"] for x in res if x["policy"] == pol) / \
            sum(x["n_dec"] for x in res if x["policy"] == pol)
        s["by_pattern"] = {p: 1 - statistics.fmean(x["mean_wait"] for x in res if x["policy"] == pol and x["pattern"] == p)
                           / statistics.fmean(x["mean_wait"] for x in res if x["policy"] == "ETA" and x["pattern"] == p)
                           for p in C.PATTERNS}
        if pol != "teacher":
            s["imitation_on_cmp_teacher_states"] = E.imitation(MLP.load(models[pol]), rows)
            s["share_of_teacher_gain"] = None
        summ[pol] = s
    for pol in ("student_v1", "student_v2"):
        summ[pol]["share_of_teacher_gain"] = summ[pol]["improvement"] / summ["teacher"]["improvement"]
    summ["v2_vs_v1_ci95"] = E.boot(res, "student_v2", "student_v1")
    summ["v2_vs_v1_improvement"] = 1 - summ["student_v2"]["mean_wait"] / summ["student_v1"]["mean_wait"]
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(summ, f, ensure_ascii=False, indent=1)
    print(f"ETA          wait {e['mean_wait']:.3f}  p95 {e['p95']:.2f}  ride {e['ride']:.2f}  "
          f"{summ['ETA']['ms_per_decision']:.3f} ms/dec")
    for pol in pols[1:]:
        s = summ[pol]
        extra = ""
        if "imitation_on_cmp_teacher_states" in s:
            im = s["imitation_on_cmp_teacher_states"]
            extra = (f"  imit all {100 * im['acc']:.1f}% override {100 * im['acc_override']:.1f}% "
                     f"(always-ETA {100 * im['always_eta_acc']:.1f}%)  share {100 * s['share_of_teacher_gain']:.0f}%")
        print(f"{pol:12} wait {s['mean_wait']:.3f} ({100 * s['improvement']:+.2f}% CI[{100 * s['ci95'][0]:+.2f},"
              f"{100 * s['ci95'][1]:+.2f}])  p95 {100 * s['p95_change']:+.1f}%  ride {100 * s['ride_change']:+.1f}%  "
              f"{s['ms_per_decision']:.3f} ms/dec{extra}")
        print("             " + "  ".join(f"{p}:{100 * v:+.2f}%" for p, v in s["by_pattern"].items()))
    print(f"v2 vs v1: {100 * summ['v2_vs_v1_improvement']:+.2f}% CI[{100 * summ['v2_vs_v1_ci95'][0]:+.2f},"
          f"{100 * summ['v2_vs_v1_ci95'][1]:+.2f}]   wall {wall:.0f}s")


if __name__ == "__main__":
    {"train": train, "compare": compare}[sys.argv[1]]()
