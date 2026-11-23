"""학생 특징: 실제 차원, A/B 교환, 관측만 사용 (미래·숨은 목적지 비의존)."""
import unittest

from lmsim import config as C
from lmsim.policies import ETA
from lmsim.scenario import PassengerSpec, Scenario, generate
from lmsim.sim import Simulator
from lmsim.student_features import CAR_DIM, FEATURE_DIM, features, swap_ab

DEV = C.SEED_RANGES["dev"][0]


class Rec:
    name = "rec"

    def __init__(self):
        self.X = []

    def reset(self):
        pass

    def assign(self, obs):
        self.X.append((obs.time, features(obs)))
        return ETA(1.0).assign(obs)


def collect(sc):
    r = Rec()
    Simulator(sc, r, warmup_s=0, measure_s=600).run()
    return r.X


class TestStudentFeatures(unittest.TestCase):
    def test_dimension(self):
        X = collect(generate("lunch", 8.0, DEV + 80, "dev", duration_s=600))
        self.assertEqual(FEATURE_DIM, 95)
        self.assertTrue(all(len(x) == FEATURE_DIM for _, x in X))
        self.assertGreater(len(X), 30)

    def test_swap_ab(self):
        x = list(range(FEATURE_DIM))
        y = swap_ab(x)
        self.assertEqual(y[2:2 + CAR_DIM], x[2 + CAR_DIM:2 + 2 * CAR_DIM])
        self.assertEqual(swap_ab(y), x)

    def test_independent_of_future_and_hidden_destinations(self):
        tau = 300.0
        sc = generate("general", 9.0, DEV + 81, "dev", duration_s=600)
        alt = []
        for p in sc.passengers:      # tau 이후 도착 제거 + 모든 목적지를 같은 방향 다른 층으로
            if p.t >= tau:
                continue
            d = 1 if p.dest > p.origin else -1
            cands = [f for f in range(1, C.FLOORS + 1) if (f - p.origin) * d > 0]
            alt.append(PassengerSpec(p.pid, p.t, p.origin, cands[(p.pid * 3) % len(cands)]))
        # 목적지를 바꾸면 탑승 후 카 호출이 달라지므로, 비교는 첫 탑승 이전 결정까지만
        a = collect(sc)
        b = collect(Scenario(sc.pattern, sc.rate_per_min, None, "dev", tuple(alt)))
        first_board = 3.0    # 첫 승객 문열림(>=2초)+탑승 1초 이전
        fa = [x for t, x in a if t < first_board]
        fb = [x for t, x in b if t < first_board]
        self.assertEqual(fa, fb)
        # 미래 도착만 바꾼 경우: tau 이전 결정 특징 전부 동일
        keep = tuple(p for p in sc.passengers if p.t < tau)
        c = collect(Scenario(sc.pattern, sc.rate_per_min, None, "dev", keep))
        self.assertEqual([x for t, x in a if t < tau], [x for t, x in c if t < tau])


if __name__ == "__main__":
    unittest.main()
