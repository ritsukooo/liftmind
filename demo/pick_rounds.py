"""게임용 승객 목록 후보를 만들고 난이도를 잰다 (시연 전용, 연구 결과와 무관).

저장소 루트에서 python -m demo.pick_rounds. 결과를 demo/rounds.py에 옮겨 적는다.
난이도 = 초보자 모형(가까운 차를 고르되 일정 확률로 아무 차나 선택)이 학생 AI를 이기는 비율.
연구용 시드 범위와 겹치지 않게 별도 이름공간의 난수를 쓴다.
"""
from __future__ import annotations

import sys

from demo.ai import load_ai
from lmsim.policies import Nearest
from lmsim.scenario import _draw_od, derive_rng, from_list
from lmsim.sim import Simulator

INIT_FLOORS = (1, 10)
MISTAKE = 0.25         # 초보자가 아무 차나 고르는 비율
TRIALS = 60
N_CANDIDATES = {"easy": 150, "normal": 150, "rush": 500}
# 이름: (교통 패턴, 승객 수, 처음 간격, 마지막 간격(초), 목표 승률 범위)
LEVELS = {
    "easy": ("general", 12, 14, 6, (0.50, 0.65)),
    "normal": ("general", 15, 12, 4, (0.30, 0.45)),
    "rush": ("up_peak", 16, 9, 2, (0.12, 0.30)),
}


class Novice:
    name = "novice"

    def __init__(self, rng):
        self.rng = rng

    def assign(self, obs):
        if self.rng.random() < MISTAKE:
            return int(self.rng.random() * len(obs.cars))
        return Nearest().assign(obs)


def make(level, i):
    """간격이 점점 짧아지는 승객 목록."""
    pattern, n, first, last, _ = LEVELS[level]
    rng = derive_rng("demo-game", level, i)
    t, out = 0, []
    for j in range(n):
        out.append((t,) + _draw_od(rng, pattern))
        gap = first + (last - first) * j / (n - 2)
        t += max(1, round(gap * (0.7 + 0.6 * rng.random())))
    return tuple(out)


def play(passengers, pattern, policy):
    sim = Simulator(from_list(passengers, pattern), policy, init_floors=INIT_FLOORS,
                    warmup_s=0, measure_s=passengers[-1][0] + 1)
    r = sim.run()
    return round(r.metrics["mean_wait"], 2), r.n_decisions, max(p.t_alight_done for p in sim.pax)


def main(only=None):
    ai = load_ai()
    for level, (pattern, _, _, _, (lo, hi)) in LEVELS.items():
        if only and level != only:
            continue
        rates, shown = [], 0
        for i in range(N_CANDIDATES[level]):
            ps = make(level, i)
            a, calls, end = play(ps, pattern, ai)
            rate = sum(play(ps, pattern, Novice(derive_rng("demo-novice", level, i, k)))[0] < a
                       for k in range(TRIALS)) / TRIALS
            rates.append(rate)
            length = end / 3.0 + 1.5 * calls          # 예상 실제 시간: 3배속 + 호출당 선택 1.5초
            if lo <= rate <= hi and 55 <= length <= 78 and shown < 4:
                shown += 1
                print(level, i, "win %.2f ai %.2f calls %d length %.0fs" % (rate, a, calls, length))
                print("   ", ps)
        rates.sort()
        print("%s: 후보 %d개 승률 중앙값 %.2f, 평균 %.2f\n" % (
            level, len(rates), rates[len(rates) // 2], sum(rates) / len(rates)))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
