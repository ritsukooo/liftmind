"""[거부됨 - 1차 보정, 2026-11-09] 포화 처리량이 정체하지 않아(spread 1.07~1.35) rho 눈금이
틀어짐 (rho=0.8에서 출근·점심·일반 포화). 기록 보존용이며 다시 실행해도 기존 결과 파일이
있으면 아무것도 쓰지 않는다. 대체: scripts/calibrate_v2.py

수송능력 보정 (보정 전용 시드 70000-70049만 사용).

절차 (실행 전 고정):
  1. 포화 측정: 패턴별로 과부하 도착률 OVERLOAD(승객/분) x 보정 시드 SAT_SEEDS에서
     ETA(w=1.0)를 돌려 측정 구간(5~35분)에 하차 완료된 승객 수 / 30분 = 처리량.
     수송능력 C[패턴] = 모든 과부하 실행 처리량의 평균.
     정체 확인: 과부하율별 평균 처리량의 (최대/최소)가 1.05 이하이면 plateau_ok.
  2. 교통량 표: rate(패턴, rho) = round(rho x C[패턴], 2) 승객/분 (학습 3개 + 미학습 2개).
  3. 안정성 확인: STAB_SEEDS에서 20셀 x ETA(w=1.0) 실행, 미하차 승객 수 보고.
결과는 results/calibration.json에 한 번만 기록하며, 이미 있으면 덮어쓰지 않는다.
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lmsim import config as C                   # noqa: E402
CALIB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "results", "calibration_v1_rejected.json")
from lmsim.policies import ETA                  # noqa: E402
from lmsim.scenario import generate             # noqa: E402
from lmsim.sim import DONE, Simulator           # noqa: E402

OVERLOAD = (30.0, 45.0, 60.0)
SAT_SEEDS = range(70000, 70010)
STAB_SEEDS = range(70020, 70030)
CALIB_W = 1.0


def throughput_per_min(sim) -> float:
    lo, hi = sim.warmup_s, sim.warmup_s + sim.measure_s
    n = sum(1 for p in sim.pax if p.state == DONE and lo <= p.t_alight_done < hi)
    return n / (sim.measure_s / 60.0)


def main():
    if os.path.exists(CALIB_PATH):
        sys.exit(f"{CALIB_PATH} already exists; calibration is frozen. Not overwriting.")
    t_all = time.perf_counter()
    out = {"procedure": __doc__.strip(), "policy": f"ETA(w={CALIB_W})",
           "overload_per_min": OVERLOAD, "sat_seeds": [SAT_SEEDS[0], SAT_SEEDS[-1]],
           "stab_seeds": [STAB_SEEDS[0], STAB_SEEDS[-1]],
           "capacity_per_min": {}, "throughput_by_overload": {}, "plateau_ok": {},
           "rate_per_min": {}, "stability": {}}

    print("== 1. 포화 처리량 (승객/분)")
    for pat in C.PATTERNS:
        by_rate, allv = {}, []
        for lam in OVERLOAD:
            vals = []
            for s in SAT_SEEDS:
                sim = Simulator(generate(pat, lam, s, "calib"), ETA(CALIB_W), drain_cap_s=0.0)
                sim.run()
                vals.append(throughput_per_min(sim))
            by_rate[f"{lam:g}"] = sum(vals) / len(vals)
            allv += vals
        cap = sum(allv) / len(allv)
        spread = max(by_rate.values()) / min(by_rate.values())
        out["capacity_per_min"][pat] = round(cap, 3)
        out["throughput_by_overload"][pat] = {k: round(v, 3) for k, v in by_rate.items()}
        out["plateau_ok"][pat] = spread <= 1.05
        print(f"{pat:10} C={cap:6.2f}  " + "  ".join(f"@{k}:{v:6.2f}" for k, v in by_rate.items())
              + f"  spread={spread:.3f}")

    print("== 2. 교통량 표 (승객/분)")
    for pat in C.PATTERNS:
        out["rate_per_min"][pat] = {f"{r:g}": round(r * out["capacity_per_min"][pat], 2)
                                    for r in sorted(C.RHO_TRAINED + C.RHO_UNSEEN)}
        print(f"{pat:10} " + "  ".join(f"rho{k}={v:5.2f}" for k, v in out["rate_per_min"][pat].items()))

    print("== 3. 안정성 (보정 시드, ETA w=1)")
    for pat in C.PATTERNS:
        out["stability"][pat] = {}
        for rk, lam in out["rate_per_min"][pat].items():
            rs = [Simulator(generate(pat, lam, s, "calib"), ETA(CALIB_W)).run() for s in STAB_SEEDS]
            unfin = sum(r.unfinished for r in rs)
            mw = sum(r.metrics["mean_wait"] for r in rs) / len(rs)
            p95 = sum(r.metrics["p95_wait"] for r in rs) / len(rs)
            lit = sum(r.little["ratio"] for r in rs) / len(rs)
            out["stability"][pat][rk] = {"unfinished": unfin, "mean_wait": round(mw, 2),
                                        "p95_wait": round(p95, 2), "little_ratio": round(lit, 3)}
            print(f"{pat:10} rho={rk:4} rate={lam:5.2f} wait={mw:6.1f} p95={p95:6.1f} "
                  f"unfinished={unfin} little={lit:.3f}")

    out["wall_s"] = round(time.perf_counter() - t_all, 1)
    os.makedirs(os.path.dirname(CALIB_PATH), exist_ok=True)
    with open(CALIB_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"wrote {CALIB_PATH}  ({out['wall_s']} s)")


if __name__ == "__main__":
    main()
