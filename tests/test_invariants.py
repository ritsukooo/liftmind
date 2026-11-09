"""자동 검증기 동작, 결정성, 동일 시나리오, 미래 정보 비의존성, 봉인 시드 차단."""
import unittest
from dataclasses import replace

from lmsim import config as C
from lmsim.policies import ETA, Nearest, RoundRobin
from lmsim.scenario import Scenario, from_list, generate
from lmsim.sim import Simulator, run
from lmsim.validate import InvariantError, check_state

from tests.test_hand import Fixed

DEV = C.SEED_RANGES["dev"][0]
POLICIES = (RoundRobin, Nearest, ETA)


class TestFaultInjection(unittest.TestCase):
    def _sim(self, items=((0, 5, 8),), **kw):
        return Simulator(from_list(list(items)), Fixed(), init_floors=[1, 10], **kw)

    def _arrive(self, s, pid=0):
        s._on_arrival(s.pax[pid])

    def test_detects_capacity_overflow(self):
        s = self._sim([(0, 1, 10)] * 9)
        s._full = lambda car: False                   # 결함 주입: 정원 검사 제거
        with self.assertRaises(InvariantError):
            s.run()

    def test_detects_moving_with_open_door(self):
        s = self._sim()
        self._arrive(s)
        car = s.cars[0]
        self.assertEqual(car.phase, "MOVING")
        car.door = "OPEN"
        with self.assertRaises(InvariantError):
            check_state(s)

    def test_detects_lost_passenger(self):
        s = self._sim()
        self._arrive(s)
        s.waiting[(5, 1)].clear()
        with self.assertRaises(InvariantError):
            check_state(s)

    def test_detects_duplicate_passenger(self):
        s = self._sim()
        self._arrive(s)
        s.cars[1].onboard.append(0)
        with self.assertRaises(InvariantError):
            check_state(s)

    def test_detects_time_reversal(self):
        s = self._sim()
        s.last_t, s.now = 10.0, 5.0
        with self.assertRaises(InvariantError):
            check_state(s)

    def test_detects_invalid_policy_output(self):
        class Bad(Fixed):
            def assign(self, obs):
                return 7
        s = Simulator(from_list([(0, 5, 8)]), Bad(), init_floors=[1, 10])
        with self.assertRaises(InvariantError):
            s.run()


class TestScenarios(unittest.TestCase):
    def test_sealed_seeds_blocked(self):
        for split in ("test_trained", "test_unseen"):
            lo = C.SEED_RANGES[split][0]
            with self.assertRaises(C.SealedSeedError):
                generate("lunch", 5.0, lo, split)

    def test_seed_range_enforced(self):
        with self.assertRaises(ValueError):
            generate("lunch", 5.0, 5, "dev")

    def test_evaluation_plan(self):
        plan = C.evaluation_plan()
        self.assertEqual(plan["validation"], 300)
        self.assertEqual(plan["pilot"], 60)
        self.assertEqual(plan["test_A"], (600, 200))
        self.assertEqual(plan["test_B"], (360, 120))

    def test_same_scenario_all_policies_and_determinism(self):
        for pattern in C.PATTERNS:
            sc = generate(pattern, 5.0, DEV, "dev")
            digests = set()
            for P in POLICIES:
                r1, r2 = run(sc, P()), run(sc, P())
                self.assertEqual(r1.metrics, r2.metrics)
                self.assertEqual(r1.unfinished, 0)
                digests.add(r1.scenario_digest)
            self.assertEqual(len(digests), 1)
            self.assertEqual(sc.digest(), generate(pattern, 5.0, DEV, "dev").digest())

    def test_decisions_independent_of_future(self):
        """시각 tau 이후의 실제 도착을 바꿔도 tau 이전의 모든 결정은 같아야 한다."""
        tau = 900.0
        for pattern in C.PATTERNS:
            base = generate(pattern, 6.0, DEV + 1, "dev")
            other = generate(pattern, 6.0, DEV + 2, "dev")
            past = [p for p in base.passengers if p.t < tau]
            fut = [replace(p, pid=len(past) + i) for i, p in
                   enumerate(q for q in other.passengers if q.t >= tau)]
            alt = Scenario(pattern, base.rate_per_min, None, "dev", tuple(past + fut))
            for P in POLICIES:
                d1 = [d for d in run(base, P(), record_decisions=True).decisions if d[0] < tau]
                d2 = [d for d in run(alt, P(), record_decisions=True).decisions if d[0] < tau]
                self.assertGreater(len(d1), 10)
                self.assertEqual(d1, d2, f"{pattern} {P.__name__}")


if __name__ == "__main__":
    unittest.main()
