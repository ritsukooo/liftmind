"""개발 시드에서 Rollout(K=16, H=120) vs 고정 ETA(w=1.0) 소규모 비교와 실행시간 측정.

검증·테스트 시드는 쓰지 않는다. K·H 튜닝이 아니다. 결과는 성능 근거가 아니며 동작 확인용이다.
"""
from __future__ import annotations

import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lmsim import config as C                                        # noqa: E402
from lmsim.cells import load_calibration, load_eta_w, rate_for       # noqa: E402
from lmsim.policies import ETA                                       # noqa: E402
from lmsim.rollout import Rollout                                    # noqa: E402
from lmsim.scenario import derive_rng, generate                      # noqa: E402
from lmsim.sim import run                                            # noqa: E402

SEEDS = (60040, 60041)
RHOS = (0.6, 0.8)


def main():
    calib, w = load_calibration(), load_eta_w()
    assert w == 1.0
    rows, all_dec_s = [], []
    t_all = time.perf_counter()
    for pat in C.PATTERNS:
        for rho in RHOS:
            rate = rate_for(pat, rho, calib)
            for s in SEEDS:
                sc = generate(pat, rate, s, "dev")
                re = run(sc, ETA(w))
                tseed = derive_rng("teacher-seed", pat, rho, s).randrange(2**31)
                teacher = Rollout(base_w=w, seed=tseed)
                rr = run(sc, teacher)
                assert re.scenario_digest == rr.scenario_digest
                n = len(teacher.log)
                differ = sum(1 for x in teacher.log if x[4] == "override")
                ties = sum(1 for x in teacher.log if x[4] == "tie")
                assert differ == sum(1 for x in teacher.log if x[2] != x[1])
                all_dec_s += [x[5] for x in teacher.log]
                rows.append((pat, rho, s, re, rr, n, differ, ties))
                print(f"{pat:10} rho={rho:g} seed={s} ETA wait={re.metrics['mean_wait']:6.2f} "
                      f"p95={re.metrics['p95_wait']:6.1f} | RO wait={rr.metrics['mean_wait']:6.2f} "
                      f"p95={rr.metrics['p95_wait']:6.1f} | impr={100*(1-rr.metrics['mean_wait']/re.metrics['mean_wait']):+6.2f}% "
                      f"dec={n} agree={n - differ - ties} tie={ties} override={differ} | "
                      f"ETA {re.wall_s:5.2f}s RO {rr.wall_s:6.1f}s",
                      flush=True)
    me = statistics.fmean(r[3].metrics["mean_wait"] for r in rows)
    mr = statistics.fmean(r[4].metrics["mean_wait"] for r in rows)
    pe = statistics.fmean(r[3].metrics["p95_wait"] for r in rows)
    pr = statistics.fmean(r[4].metrics["p95_wait"] for r in rows)
    ride_e = statistics.fmean(r[3].metrics["mean_ride"] for r in rows)
    ride_r = statistics.fmean(r[4].metrics["mean_ride"] for r in rows)
    print("== pooled (dev only, 16 episodes)")
    print(f"mean wait ETA {me:.2f}  RO {mr:.2f}  improvement {100*(1-mr/me):+.2f}%")
    print(f"mean p95  ETA {pe:.2f}  RO {pr:.2f}  change {100*(pr/pe-1):+.2f}%")
    print(f"mean ride ETA {ride_e:.2f}  RO {ride_r:.2f}  change {100*(ride_r/ride_e-1):+.2f}%")
    for pat in C.PATTERNS:
        sub = [r for r in rows if r[0] == pat]
        a = statistics.fmean(r[3].metrics["mean_wait"] for r in sub)
        b = statistics.fmean(r[4].metrics["mean_wait"] for r in sub)
        print(f"  {pat:10} ETA {a:6.2f}  RO {b:6.2f}  {100*(1-b/a):+6.2f}%")
    tot_dec = sum(r[5] for r in rows)
    n_over, n_tie = sum(r[6] for r in rows), sum(r[7] for r in rows)
    print(f"decisions {tot_dec}: agree {tot_dec - n_over - n_tie} ({100*(tot_dec - n_over - n_tie)/tot_dec:.1f}%)  "
          f"tie {n_tie} ({100*n_tie/tot_dec:.1f}%)  override {n_over} ({100*n_over/tot_dec:.1f}%)")
    ds = sorted(all_dec_s)
    print(f"teacher ms/decision: median {1000*ds[len(ds)//2]:.1f}  p95 {1000*ds[int(0.95*len(ds))]:.1f}  "
          f"max {1000*ds[-1]:.1f}")
    eta_us = 1e6 * sum(r[3].policy_s for r in rows) / sum(r[3].n_decisions for r in rows)
    print(f"ETA us/decision: {eta_us:.0f}")
    print(f"episode wall: ETA mean {statistics.fmean(r[3].wall_s for r in rows):.2f}s  "
          f"RO mean {statistics.fmean(r[4].wall_s for r in rows):.1f}s  total {time.perf_counter()-t_all:.0f}s")


if __name__ == "__main__":
    main()
