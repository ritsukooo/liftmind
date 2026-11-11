"""ETA w 선택 (검증 세트, 사전 등록 규칙: docs/experiment_log.md '2026-11-09 ETA w 선택').

검증 시드 10000-10024 x 학습 12셀. 봉인 시드와 rho 0.3/0.95는 사용하지 않는다.
"""
from __future__ import annotations

import json
import os
import random
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lmsim import config as C                                        # noqa: E402
from lmsim.cells import ROOT, load_calibration, rate_for, trained_cells  # noqa: E402
from lmsim.policies import ETA                                       # noqa: E402
from lmsim.scenario import generate                                  # noqa: E402
from lmsim.sim import run                                            # noqa: E402

CANDIDATES = (0.0, 0.5, 1.0)
PREFERENCE = (1.0, 0.5, 0.0)            # 최종 동률 처리 순서
TIE_REL = 0.005
VAL_LO = C.SEED_RANGES["val"][0]
SEEDS = range(VAL_LO, VAL_LO + C.VAL_SEEDS_PER_CELL)
N_BOOT, BOOT_SEED = 10_000, 20261109
OUT = os.path.join(ROOT, "results", "eta_w_selection.json")


def select(M, P95):
    best = min(M.values())
    tied = [w for w in CANDIDATES if M[w] <= best * (1 + TIE_REL)]
    if len(tied) > 1:
        bp = min(P95[w] for w in tied)
        tied = [w for w in tied if P95[w] <= bp * (1 + TIE_REL)]
    return next(w for w in PREFERENCE if w in tied), tied


def main():
    if os.path.exists(OUT):
        sys.exit(f"{OUT} exists; selection is frozen. Not overwriting.")
    assert C.VAL_SEEDS_PER_CELL == 25 and len(trained_cells()) == 12
    calib = load_calibration()                     # adopted 아니면 거부
    t_all = time.perf_counter()
    cells = trained_cells()
    ep = {w: {} for w in CANDIDATES}               # w -> cell -> [result]
    digests = {}
    for pat, rho in cells:
        rate = rate_for(pat, rho, calib)
        scs = [generate(pat, rate, s, "val") for s in SEEDS]
        digests[(pat, rho)] = [sc.digest() for sc in scs]
        for w in CANDIDATES:
            ep[w][(pat, rho)] = [run(sc, ETA(w)) for sc in scs]

    for w in CANDIDATES:                           # 동일 시나리오 확인
        for cell, rs in ep[w].items():
            assert [r.scenario_digest for r in rs] == digests[cell]

    def agg(w, key, cells_=None):
        vals = [r.metrics[key] for c in (cells_ or cells) for r in ep[w][c]]
        return statistics.fmean(vals)

    M = {w: agg(w, "mean_wait") for w in CANDIDATES}
    P95 = {w: agg(w, "p95_wait") for w in CANDIDATES}
    chosen, tied = select(M, P95)

    # 짝지은 셀 층화 부트스트랩: 1 - M(chosen)/M(other)
    rng = random.Random(BOOT_SEED)
    n = len(SEEDS)
    boot = {}
    for w in CANDIDATES:
        if w == chosen:
            continue
        a = {c: [r.metrics["mean_wait"] for r in ep[chosen][c]] for c in cells}
        b = {c: [r.metrics["mean_wait"] for r in ep[w][c]] for c in cells}
        vals = []
        for _ in range(N_BOOT):
            sa = sb = 0.0
            for c in cells:
                for _ in range(n):
                    i = rng.randrange(n)
                    sa += a[c][i]
                    sb += b[c][i]
            vals.append(1 - sa / sb)
        vals.sort()
        boot[w] = {"point": 1 - M[chosen] / M[w],
                   "ci95": [vals[int(0.025 * N_BOOT)], vals[int(0.975 * N_BOOT) - 1]]}

    wall = time.perf_counter() - t_all
    summary = {}
    for w in CANDIDATES:
        rs = [r for c in cells for r in ep[w][c]]
        summary[f"{w:g}"] = {
            "M_mean_wait": M[w], "mean_p95": P95[w],
            "frac_gt60": agg(w, "frac_wait_gt60"), "mean_ride": agg(w, "mean_ride"),
            "unfinished": sum(r.unfinished for r in rs),
            "ms_per_episode": 1000 * statistics.fmean(r.wall_s for r in rs),
            "us_per_decision": 1e6 * sum(r.policy_s for r in rs) / sum(r.n_decisions for r in rs),
            "by_pattern": {p: {"mean_wait": agg(w, "mean_wait", [c for c in cells if c[0] == p]),
                               "p95": agg(w, "p95_wait", [c for c in cells if c[0] == p])}
                           for p in C.PATTERNS},
            "by_cell": {f"{p}|{r:g}": {"mean_wait": agg(w, "mean_wait", [(p, r)]),
                                       "p95": agg(w, "p95_wait", [(p, r)]),
                                       "mean_ride": agg(w, "mean_ride", [(p, r)])}
                        for p, r in cells},
        }
    out = {"date": "2026-11-09", "rule": "argmin M; tie 0.5% -> lower P95 (0.5%) -> 1.0>0.5>0",
           "val_seeds": [SEEDS[0], SEEDS[-1]], "episodes_per_candidate": len(cells) * n,
           "selected_w": chosen, "tied_set": tied, "summary": summary,
           "paired_vs_selected": {f"{w:g}": v for w, v in boot.items()}, "wall_s": wall}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    print(f"{'w':>4} {'M_wait':>7} {'P95':>7} {'>60s':>6} {'ride':>6} {'unfin':>5} {'ms/ep':>6} {'us/dec':>7}")
    for w in CANDIDATES:
        s = summary[f"{w:g}"]
        print(f"{w:4g} {s['M_mean_wait']:7.2f} {s['mean_p95']:7.2f} {s['frac_gt60']:6.3f} "
              f"{s['mean_ride']:6.2f} {s['unfinished']:5d} {s['ms_per_episode']:6.1f} {s['us_per_decision']:7.1f}")
    print("by pattern (mean_wait / p95):")
    for p in C.PATTERNS:
        print(f"  {p:10} " + "  ".join(
            f"w{w:g}: {summary[f'{w:g}']['by_pattern'][p]['mean_wait']:6.2f}/"
            f"{summary[f'{w:g}']['by_pattern'][p]['p95']:6.2f}" for w in CANDIDATES))
    print("by cell (mean_wait):")
    for p, r in cells:
        k = f"{p}|{r:g}"
        print(f"  {k:16} " + "  ".join(f"w{w:g}: {summary[f'{w:g}']['by_cell'][k]['mean_wait']:6.2f}"
                                       for w in CANDIDATES))
    for w, v in boot.items():
        print(f"chosen w={chosen:g} vs w={w:g}: improvement {100*v['point']:+.2f}% "
              f"CI95 [{100*v['ci95'][0]:+.2f}, {100*v['ci95'][1]:+.2f}]%")
    print(f"selected w = {chosen:g} (tied set {tied})  wall {wall:.1f}s  wrote {OUT}")


if __name__ == "__main__":
    main()
