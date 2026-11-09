"""개발용 시드로 정상 실행·실행시간 확인. 봉인 시드는 사용하지 않는다.

교통량은 아직 rho 보정 전이므로 승객/분 원값으로 지정한다.
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lmsim import config as C                       # noqa: E402
from lmsim.policies import ETA, Nearest, RoundRobin  # noqa: E402
from lmsim.scenario import generate                 # noqa: E402
from lmsim.sim import run                           # noqa: E402

RATES = (3.0, 6.0, 9.0)
SEEDS = range(C.SEED_RANGES["dev"][0], C.SEED_RANGES["dev"][0] + 3)
POLICIES = (RoundRobin, Nearest, lambda: ETA(1.0))


def main():
    t_all = time.perf_counter()
    print(f"{'pattern':10} {'rate':>4} {'policy':12} {'pax':>5} {'wait':>6} {'p95':>6} "
          f"{'>60s':>5} {'ride':>6} {'unfin':>5} {'little':>6} {'ms/ep':>7} {'us/dec':>7}")
    for pattern in C.PATTERNS:
        for rate in RATES:
            scs = [generate(pattern, rate, s, "dev") for s in SEEDS]
            for P in POLICIES:
                rs = [run(sc, P()) for sc in scs]
                n = len(rs)
                m = {k: sum(r.metrics[k] for r in rs) / n for k in ("mean_wait", "p95_wait",
                                                                     "frac_wait_gt60", "mean_ride")}
                little = sum(r.little["ratio"] for r in rs) / n
                ms = 1000 * sum(r.wall_s for r in rs) / n
                dec = sum(r.n_decisions for r in rs)
                us = 1e6 * sum(r.policy_s for r in rs) / max(dec, 1)
                print(f"{pattern:10} {rate:4.0f} {rs[0].policy:12} {sum(r.n_measured for r in rs)//n:5d} "
                      f"{m['mean_wait']:6.1f} {m['p95_wait']:6.1f} {m['frac_wait_gt60']:5.2f} "
                      f"{m['mean_ride']:6.1f} {sum(r.unfinished for r in rs):5d} {little:6.3f} "
                      f"{ms:7.0f} {us:7.0f}")
    # 검증기 오버헤드
    sc = generate("lunch", 9.0, SEEDS[0], "dev")
    for chk in (True, False):
        t = time.perf_counter()
        for _ in range(3):
            run(sc, ETA(1.0), check=chk)
        print(f"check={chk}: {1000 * (time.perf_counter() - t) / 3:.0f} ms/episode (lunch, 9/min, ETA)")
    print(f"total {time.perf_counter() - t_all:.1f} s")


if __name__ == "__main__":
    main()
