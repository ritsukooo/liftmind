"""수송능력 보정 v2: 안정 경계 기준 (2026-11-09 사전 등록).

정책: ETA(w=1.0) 고정 (이후 검증 결과로 변경하지 않음).
시드 (보정 전용 범위 70000-70049 안에서, v1과 겹치지 않는 시드):
  탐색 SEARCH_SEEDS = 70030-70039, 확인 CONFIRM_SEEDS = 70040-70049.
판정 규칙: lmsim/stability.py (RULE_VERSION stability_v2).

절차:
  1. 패턴별 이분 탐색. 하한 LO=3.0, 상한 HI=30.0 승객/분.
     LO가 안정이 아니거나 HI가 불안정이 아니면 중단.
     구간 폭이 TOL=0.25 승객/분 이하가 될 때까지 mid를 판정해 갱신.
     C[패턴] = 안정으로 판정된 최대 도착률 (최종 lo).
  2. 교통량 표: rate(패턴, rho) = round(rho x C, 2).
  3. 확인: CONFIRM_SEEDS로 20셀(4패턴 x 5 rho)을 같은 규칙으로 판정.
  4. 채택 규칙: 학습 rho(0.4, 0.6, 0.8) 12셀이 모두 안정이면 status="adopted",
     아니면 "not_adopted". rho 0.3/0.95는 측정 결과 그대로 보고하고 채택 조건에 넣지 않음.
결과: results/calibration_v2.json (이미 있으면 덮어쓰지 않음).
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lmsim import config as C                       # noqa: E402
from lmsim import stability as S                    # noqa: E402
from lmsim.cells import CALIB_PATH                  # noqa: E402
from lmsim.policies import ETA                      # noqa: E402
from lmsim.scenario import generate                 # noqa: E402
from lmsim.sim import Simulator                     # noqa: E402

CALIB_W = 1.0
SEARCH_SEEDS = range(70030, 70040)
CONFIRM_SEEDS = range(70040, 70050)
LO, HI, TOL = 3.0, 30.0, 0.25


def judge(pattern, rate, seeds):
    vs = []
    for s in seeds:
        sim = Simulator(generate(pattern, rate, s, "calib"), ETA(CALIB_W))
        res = sim.run()                 # 검증기 항상 켜짐
        vs.append(S.seed_verdict(sim, res))
    return S.rate_verdict(vs)


def fmt(rate, v):
    return (f"rate={rate:6.2f} stable={str(v['stable']):5} pass={v['n_pass']:2d}/10 "
            f"med_g={v['median_g']:6.2f} G={v['mean_G']:7.2f} wait={v['mean_wait']:6.1f} "
            f"p95={v['p95_wait']:6.1f} qend_max={v['max_q_end']:4d} unfin={v['unfinished']:4d} "
            f"drain_max={v['max_drain_s']:7.1f} fails={v['fails']}")


def main():
    if os.path.exists(CALIB_PATH):
        sys.exit(f"{CALIB_PATH} already exists; not overwriting.")
    t_all = time.perf_counter()
    out = {"version": "calibration_v2", "date": "2026-11-09", "procedure": __doc__.strip(),
           "rules": S.RULES, "policy": f"ETA(w={CALIB_W})",
           "search_seeds": [SEARCH_SEEDS[0], SEARCH_SEEDS[-1]],
           "confirm_seeds": [CONFIRM_SEEDS[0], CONFIRM_SEEDS[-1]],
           "search": {}, "capacity_per_min": {}, "rate_per_min": {}, "confirm": {}}

    print("== 1. 이분 탐색 (탐색 시드)")
    for pat in C.PATTERNS:
        log = []
        vlo, vhi = judge(pat, LO, SEARCH_SEEDS), judge(pat, HI, SEARCH_SEEDS)
        log += [(LO, vlo), (HI, vhi)]
        print(f"{pat:10} LO {fmt(LO, vlo)}\n{pat:10} HI {fmt(HI, vhi)}")
        if not vlo["stable"] or vhi["stable"]:
            out["search"][pat] = [(r, v) for r, v in log]
            out["status"] = "aborted_bounds"
            break
        lo, hi = LO, HI
        while hi - lo > TOL:
            mid = round((lo + hi) / 2, 4)
            v = judge(pat, mid, SEARCH_SEEDS)
            log.append((mid, v))
            print(f"{pat:10}    {fmt(mid, v)}")
            lo, hi = (mid, hi) if v["stable"] else (lo, mid)
        out["search"][pat] = [{"rate": r, **v} for r, v in log]
        out["capacity_per_min"][pat] = lo
        print(f"{pat:10} C = {lo:.3f} /min")

    if out.get("status") != "aborted_bounds":
        print("== 2. 교통량 표 / 3. 확인 (확인 시드)")
        all_trained_ok = True
        for pat in C.PATTERNS:
            out["rate_per_min"][pat], out["confirm"][pat] = {}, {}
            for rho in sorted(C.RHO_TRAINED + C.RHO_UNSEEN):
                rate = round(rho * out["capacity_per_min"][pat], 2)
                v = judge(pat, rate, CONFIRM_SEEDS)
                out["rate_per_min"][pat][f"{rho:g}"] = rate
                out["confirm"][pat][f"{rho:g}"] = v
                if rho in C.RHO_TRAINED and not v["stable"]:
                    all_trained_ok = False
                print(f"{pat:10} rho={rho:<4g} {fmt(rate, v)}  Q={[round(q, 2) for q in v['mean_Q']]}")
        out["status"] = "adopted" if all_trained_ok else "not_adopted"

    out["wall_s"] = round(time.perf_counter() - t_all, 1)
    os.makedirs(os.path.dirname(CALIB_PATH), exist_ok=True)
    with open(CALIB_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1, default=float)
    print(f"status={out['status']}  wrote {CALIB_PATH}  ({out['wall_s']} s)")


if __name__ == "__main__":
    main()
