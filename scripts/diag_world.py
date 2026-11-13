"""가상 세계 생성 정확도 진단 (개발 시드 전용, 진단 목적으로만 실제 숨은 상태를 비교에 사용).

- G3/G5: 문 열림·승하차 중인 차의 '현재 층 하차자' 수: 실제 vs 가상 (v2 규칙) vs 구 규칙(v1).
  phantom = 실제 하차자인데 가상에서 다른 층으로 배정된 인원, false = 가상에서만 하차자로 배정된 인원.
  v1 규칙은 현재 층을 목적지로 배정하지 않았고 진행 중 하차자도 포함했으므로 phantom_v1 = 실제 현재 층 하차자 수
  (진행 중 하차자 포함), false_v1 = 0.
- G1: 배정 호출당 실제 대기 인원 vs v2 기대값(1 + lambda_fd x 경과) vs v1(1명).
- 정보 격차: 가상 세계의 대기/탑승 정보를 실제 값으로 바꾸면 결정이 바뀌는 비율 (같은 가상 미래 사용).
실제 운행은 ETA(w=1.0)로 한다 (상태 분포 확인용).
"""
from __future__ import annotations

import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lmsim import config as C                                              # noqa: E402
from lmsim.cells import load_calibration, rate_for                         # noqa: E402
from lmsim.policies import ETA                                             # noqa: E402
from lmsim.rollout import World, expected_waiting, rollout_cost, sample_world  # noqa: E402
from lmsim.scenario import derive_rng, generate                            # noqa: E402
from lmsim.sim import DWELL, OPENING, Simulator                            # noqa: E402

K, H, TIE = 16, 120.0, 0.5
SEED = 60050
FLIP_EVERY = 3


def choose(cs, eta):
    best = min(range(len(cs)), key=lambda i: (cs[i], i != eta, i))
    return eta if cs[eta] - cs[best] < TIE else best


class Probe:
    name = "probe"

    def __init__(self, sc):
        self.sc, self.sim, self.i = sc, None, 0
        self.g3 = []      # (true_f, phantom_v2, false_v2, phantom_v1)
        self.g1 = []      # (true, expected_v2)
        self.flips = []   # dict variant -> flipped?

    def reset(self):
        self.i = 0

    def assign(self, obs):
        s = self.sim
        eta = ETA(1.0).assign(obs)
        worlds = [sample_world(obs, derive_rng("DIAGW", self.sc.digest(), self.i, k), H) for k in range(K)]
        for c, co in zip(s.cars, obs.cars):
            if c.phase not in (OPENING, DWELL):
                continue
            inprog = c.xfer[1] if c.xfer and c.xfer[0] == "alight" else None
            true_f_incl = sum(1 for pid in c.onboard if s.pax[pid].dest == c.floor)
            true_f = sum(1 for pid in c.onboard if s.pax[pid].dest == c.floor and pid != inprog)
            ph, fa = [], []
            for w in worlds:
                vf = sum(1 for ci, d in w.onboard if ci == c.idx and d == c.floor)
                ph.append(max(0, true_f - vf))
                fa.append(max(0, vf - true_f))
            self.g3.append((true_f_incl, statistics.fmean(ph), statistics.fmean(fa), true_f_incl))
        ew = expected_waiting(obs)
        for f, d, _, _ in obs.hall_calls:
            if (f, d) != obs.new_call:
                self.g1.append((len(s.waiting.get((f, d), ())), ew[(f, d)]))
        if self.i % FLIP_EVERY == 0:
            tw = tuple((s.pax[pid].t_arrive, s.pax[pid].origin, s.pax[pid].dest)
                       for q in s.waiting.values() for pid in q)
            to = tuple((c.idx, s.pax[pid].dest) for c in s.cars for pid in c.onboard
                       if not (c.xfer and c.xfer[0] == "alight" and c.xfer[1] == pid))
            var = {"base": worlds,
                   "trueW": [World(tw, w.onboard, w.future) for w in worlds],
                   "trueO": [World(w.waiting, to, w.future) for w in worlds],
                   "trueWO": [World(tw, to, w.future) for w in worlds]}
            ch = {}
            for name, ws in var.items():
                cs = [statistics.fmean(rollout_cost(obs, w, c, 1.0, H) for w in ws) for c in range(2)]
                ch[name] = choose(cs, eta)
            self.flips.append({v: ch[v] != ch["base"] for v in ("trueW", "trueO", "trueWO")})
        self.i += 1
        return eta


def main():
    calib = load_calibration()
    t0 = time.perf_counter()
    print(f"{'cell':16} | G3 (승하차 중 차-결정): {'n':>4} {'true_f':>6} {'ph_v1':>6} {'ph_v2':>6} {'false_v2':>8} | "
          f"G1 호출당: {'true':>5} {'v2_exp':>6} {'v1':>3} {'|e|v2':>6} {'|e|v1':>6} | "
          f"뒤집힘: {'trueW':>6} {'trueO':>6} {'trueWO':>6}")
    for pat in C.PATTERNS:
        for rho in (0.6, 0.8, 0.95):
            sc = generate(pat, rate_for(pat, rho, calib), SEED, "dev")
            pr = Probe(sc)
            s = Simulator(sc, pr)
            pr.sim = s
            s.run()
            g3, g1, fl = pr.g3, pr.g1, pr.flips
            mean = statistics.fmean
            print(f"{pat + '|' + str(rho):16} | {len(g3):4d} {mean(x[0] for x in g3):6.2f} "
                  f"{mean(x[3] for x in g3):6.2f} {mean(x[1] for x in g3):6.2f} {mean(x[2] for x in g3):8.2f} | "
                  f"{mean(x[0] for x in g1):5.2f} {mean(x[1] for x in g1):6.2f} {1:3d} "
                  f"{mean(abs(x[0] - x[1]) for x in g1):6.2f} {mean(abs(x[0] - 1) for x in g1):6.2f} | "
                  f"{mean(f['trueW'] for f in fl):6.2f} {mean(f['trueO'] for f in fl):6.2f} "
                  f"{mean(f['trueWO'] for f in fl):6.2f}", flush=True)
    print(f"total {time.perf_counter() - t0:.0f}s")


if __name__ == "__main__":
    main()
