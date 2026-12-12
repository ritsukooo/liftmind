"""탐색 점검: 기준 정책 ETA의 w가 불리하게 정해지지 않았는지 개발 시드로 확인한다 (판정·재튜닝 용도 아님).

  .venv\\Scripts\\python.exe scripts\\audit_eta_w.py
개발 시드 60000-60019 x 학습 12셀 = 정책마다 240 시나리오. 봉인·비교 시드는 쓰지 않는다. 결과는 화면에만 출력한다.
"""
from __future__ import annotations

import multiprocessing as mp
import os
import random
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lmsim.cells import load_calibration, rate_for, trained_cells  # noqa: E402
from lmsim.mlp import MLP, StudentPolicy, resolve_result_path      # noqa: E402
from lmsim.policies import ETA                                     # noqa: E402
from lmsim.rollout import Rollout                                  # noqa: E402
from lmsim.scenario import derive_rng, generate                    # noqa: E402
from lmsim.sim import Simulator                                    # noqa: E402

NAMES = ("0.5", "1", "1.5", "2", "3", "5", "student", "teacher")
SEEDS = range(60000, 60020)
N_BOOT = 2000


def work(task):
    name, pat, rho, seed = task
    if name == "student":
        policy = StudentPolicy(MLP.load(resolve_result_path("results/mlp_v2/student_b.json")))
    elif name == "teacher":
        policy = Rollout(K=16, H=90.0, base_w=1.0, seed=derive_rng("teacher-seed", pat, rho, seed).randrange(2 ** 31))
    else:
        policy = ETA(float(name))
    m = Simulator(generate(pat, rate_for(pat, rho, load_calibration()), seed, "dev"), policy).run().metrics
    return name, ((pat, rho), seed), m["mean_wait"], m["p95_wait"], m["frac_wait_gt60"]


def main():
    cells = trained_cells()
    with mp.Pool(10) as pool:
        rows = pool.map(work, [(n, p, r, s) for n in reversed(NAMES) for p, r in cells for s in SEEDS], chunksize=2)
    data = {n: {key: values for name, key, *values in rows if name == n} for n in NAMES}
    rng = random.Random(1)
    for n in NAMES:
        def change(keys):
            return 1 - sum(data[n][k][0] for k in keys) / sum(data["1"][k][0] for k in keys)
        keys = list(data["1"])
        boots = sorted(change([(c, rng.choice(SEEDS)) for c in cells for _ in SEEDS]) for _ in range(N_BOOT))
        wait, p95, gt60 = (statistics.fmean(data[n][k][i] for k in keys) for i in range(3))
        print("%-8s wait %.3f  vs w=1 %+.2f%% CI[%+.2f, %+.2f]  p95 %.2f  >60s %.2f%%" % (
            n, wait, 100 * change(keys), 100 * boots[int(0.025 * N_BOOT)], 100 * boots[int(0.975 * N_BOOT) - 1],
            p95, 100 * gt60))


if __name__ == "__main__":
    main()
