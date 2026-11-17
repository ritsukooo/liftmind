"""용량 고려 ETA 후보 (0단계): 설계대로 경로·비용이 계산되는지 확인. 성능 비교는 하지 않는다."""
import unittest

from lmsim import config as C
from lmsim.cells import load_calibration, rate_for
from lmsim.observation import CarObs, Observation
from lmsim.policies import ETA, project
from lmsim.policies_capacity import (GUARD_OBSERVED, GUARD_PROJECTED, CapacityETA, project_capacity,
                                     start_load)
from lmsim.scenario import Scenario, from_list, generate
from lmsim.sim import Simulator

DEV = C.SEED_RANGES["dev"][0]


class Capture:
    """ETA로 운행하며 지정 결정의 관측을 저장 (target: (층, 방향) 첫 등장 또는 결정 번호)."""
    name = "capture"

    def __init__(self, call=None, index=None):
        self.eta, self.call, self.index, self.obs = ETA(1.0), call, index, None

    def reset(self):
        self.i = 0

    def assign(self, obs):
        if self.obs is None and (obs.new_call == self.call or self.i == self.index):
            self.obs = obs
        self.i += 1
        return self.eta.assign(obs)


def capture_manual(items, call):
    pol = Capture(call=call)
    Simulator(from_list(items), pol, init_floors=[1, 10], warmup_s=0.0, measure_s=1e6,
              drain_cap_s=1000.0).run()
    return pol.obs


def car(phase="IDLE", floor=3, load=0, car_calls=(), assigned=(), direction=1, serve_dir=1,
        next_floor=None, t_action_end=None, xfer_kind=None, stopped_for_car_call=False, cap=8, idx=0):
    return CarObs(idx, floor, direction, phase, load, cap, frozenset(car_calls), frozenset(assigned),
                  serve_dir, next_floor, t_action_end, xfer_kind=xfer_kind,
                  stopped_for_car_call=stopped_for_car_call)


class TestDiagnosticCases(unittest.TestCase):
    """기존 진단 사례: 손계산 비용·선택 (설계 단계에서 계산한 값)."""

    def check(self, items, call, eta_costs, cap_costs, eta_pick, cap_pick):
        obs = capture_manual(items, call)
        e, c = ETA(1.0), CapacityETA(1.0)
        for k, car_obs in enumerate(obs.cars):
            self.assertAlmostEqual(e.cost(car_obs, obs), eta_costs[k], places=9)
            self.assertAlmostEqual(c.cost(car_obs, obs), cap_costs[k], places=9)
        self.assertEqual(e.assign(obs), eta_pick)
        self.assertEqual(c.assign(obs), cap_pick)
        return obs, c

    def test_case1_full_no_carcall_before(self):
        obs, c = self.check([(0.0, 1, 10)] * 8 + [(0.0, 10, 1), (15.0, 5, 8)], (5, 1),
                            (5.5, 17.5), (26.0, 17.5), 0, 1)
        a = obs.cars[0]
        self.assertEqual((a.load, a.phase, sorted(a.car_calls)), (8, "MOVING", [10]))
        info = c.last[0]["with_new"]
        self.assertTrue(info.full_seen)
        self.assertGreaterEqual(info.bypass, 1)
        self.assertIsNone(info.guard)

    def test_case2_full_with_carcall_before(self):
        obs, c = self.check([(0.0, 1, 3)] * 4 + [(0.0, 1, 10)] * 4 + [(0.0, 10, 1), (15.0, 5, 8)], (5, 1),
                            (11.0, 17.5), (11.0, 17.5), 0, 0)
        self.assertEqual(sorted(obs.cars[0].car_calls), [3, 10])
        self.assertEqual(c.last[0]["with_new"].bypass, 0)

    def test_case3_not_full(self):
        obs, c = self.check([(0.0, 1, 10)] * 7 + [(0.0, 10, 1), (14.0, 5, 8)], (5, 1),
                            (5.5, 18.5), (5.5, 18.5), 0, 0)
        self.assertEqual(obs.cars[0].load, 7)
        self.assertFalse(c.last[0]["with_new"].full_seen)

    def test_reregister_case_dev_60004(self):
        """down_peak rho 0.6, 시드 60004, 결정 인덱스 149: 만차로 문 닫는 B에 남은 승객 재호출."""
        pat, rho, seed = "down_peak", 0.6, 60004
        sc = generate(pat, rate_for(pat, rho, load_calibration()), seed, "dev")
        pol = Capture(index=149)
        Simulator(sc, pol).run()
        obs = pol.obs
        self.assertEqual(obs.new_call, (2, -1))
        self.assertAlmostEqual(obs.time, 1341.5531705191718, places=9)
        b = obs.cars[1]
        self.assertEqual((b.phase, b.floor, b.load, sorted(b.car_calls)), ("CLOSING", 2, 8, [1]))
        e, c = ETA(1.0), CapacityETA(1.0)
        self.assertAlmostEqual(e.cost(b, obs), 4.0, places=9)
        self.assertAlmostEqual(c.cost(b, obs), 13.0, places=9)
        self.assertAlmostEqual(c.cost(obs.cars[0], obs), e.cost(obs.cars[0], obs), places=9)
        self.assertAlmostEqual(e.cost(obs.cars[0], obs), 21.3, places=1)
        self.assertEqual(e.assign(obs), 1)
        self.assertEqual(c.assign(obs), 1)
        self.assertEqual(c.last[1]["with_new"].bypass, 1)


class TestStartLoad(unittest.TestCase):
    """시작 단계 인원 처리: 진행 중 승하차를 한 번만 반영, 0~정원."""

    def test_values(self):
        cases = [
            (car("IDLE", load=5), 5),
            (car("MOVING", load=5, next_floor=4, t_action_end=1.0), 5),
            (car("OPENING", load=8, t_action_end=1.0, stopped_for_car_call=True), 7),
            (car("OPENING", load=7, t_action_end=1.0), 8),
            (car("OPENING", load=8, t_action_end=1.0), 8),            # 상한
            (car("DWELL", load=8, t_action_end=1.0, xfer_kind="alight"), 7),
            (car("DWELL", load=8, t_action_end=1.0, xfer_kind="board"), 8),
            (car("DWELL", load=0, t_action_end=1.0, xfer_kind="alight"), 0),  # 하한 (인위적 상태)
            (car("CLOSING", load=8, t_action_end=1.0), 8),
        ]
        for c, want in cases:
            self.assertEqual(start_load(c), want, (c.phase, c.load, c.xfer_kind, c.stopped_for_car_call))


class TestPhasePaths(unittest.TestCase):
    """3층, 상행 서비스, 카 호출 {10}, 새 호출 (5, 상행). 손계산 (now = 0)."""
    NEW = (5, 1)

    def eta_pair(self, c):
        cap, info = project_capacity(c, 0.0, {self.NEW})
        return cap.get(self.NEW), project(c, 0.0, {self.NEW}).get(self.NEW), info

    def test_opening_for_car_call_frees_seat(self):
        cap, base, info = self.eta_pair(car("OPENING", load=8, car_calls={10}, t_action_end=2.0,
                                            stopped_for_car_call=True))
        self.assertEqual((cap, base), (10.5, 10.5))          # L 7: 5층 정차
        self.assertFalse(info.full_seen)

    def test_opening_for_hall_call_fills_car(self):
        cap, base, info = self.eta_pair(car("OPENING", load=7, car_calls={10}, t_action_end=2.0))
        # L 8: 5층 통과 -> 10층 16.0, 정차 21.0, 하강 5층 29.0, 문열림 31.0
        self.assertEqual((cap, base), (31.0, 10.5))
        self.assertEqual(info.bypass, 1)

    def test_dwell_alight_in_progress(self):
        cap, base, info = self.eta_pair(car("DWELL", load=8, car_calls={10}, t_action_end=1.0,
                                            xfer_kind="alight"))
        self.assertEqual((cap, base), (8.5, 8.5))
        self.assertFalse(info.full_seen)

    def test_dwell_board_in_progress_not_double_counted(self):
        cap, base, info = self.eta_pair(car("DWELL", load=8, car_calls={10}, t_action_end=1.0,
                                            xfer_kind="board"))
        self.assertEqual((cap, base), (29.0, 8.5))           # L 8 (추가 +1 없음): 통과
        self.assertEqual(info.start_load, 8)

    def test_closing_full(self):
        cap, base, info = self.eta_pair(car("CLOSING", load=8, car_calls={10}, t_action_end=1.0))
        self.assertEqual((cap, base), (27.0, 6.5))
        self.assertTrue(info.full_seen)

    def test_moving_full(self):
        cap, base, info = self.eta_pair(car("MOVING", floor=2, load=8, car_calls={10}, next_floor=3,
                                            t_action_end=0.5))
        # 3층 0.5, 5층 3.5 통과, 10층 11.0, 정차 16.0, 하강 5층 24.0, 문열림 26.0
        self.assertEqual((cap, base), (26.0, 5.5))

    def test_guard_observed_start(self):
        """탑승 진행 중이라 목적층 버튼이 아직 없는 만차: 시작 상태에서 보호 규칙."""
        cap, base, info = self.eta_pair(car("DWELL", load=8, car_calls=(), t_action_end=1.0, xfer_kind="board"))
        self.assertEqual(cap, base)
        self.assertEqual(info.guard, GUARD_OBSERVED)
        self.assertFalse(info.full_seen)

    def test_guard_projected(self):
        """4층에서 1명 하차 + 1명 탑승 가정 -> L 8, 남은 카 호출 없음: 가정에서 생긴 보호 규칙."""
        c = car("MOVING", floor=2, load=8, car_calls={4}, assigned={(4, 1)}, next_floor=3, t_action_end=1.0)
        cap, info = project_capacity(c, 0.0, {(4, 1), (6, 1)})
        base = project(c, 0.0, {(4, 1), (6, 1)})
        self.assertEqual(cap, base)
        self.assertEqual(cap[(6, 1)], 14.0)
        self.assertEqual(info.guard, GUARD_PROJECTED)
        self.assertTrue(info.full_seen)                      # 3층 통과 시점은 만차 판단 사용


class Compare:
    """ETA로 운행하며 매 결정에서 두 정책의 비용·선택을 비교 기록."""
    name = "compare"

    def __init__(self):
        self.e, self.c = ETA(1.0), CapacityETA(1.0)

    def reset(self):
        self.rows = []

    def assign(self, obs):
        k = self.e.assign(obs)
        kc = self.c.assign(obs)
        for car_obs, last in zip(obs.cars, self.c.last):
            full = last["base"].full_seen or last["with_new"].full_seen
            self.rows.append((full, self.e.cost(car_obs, obs), last["cost"], k, kc))
        return k


class TestEquivalence(unittest.TestCase):
    def test_identical_when_capacity_never_binding(self):
        """정원이 매우 크면 만차 판단이 생기지 않아 모든 결정의 비용·선택이 ETA와 같다."""
        for pattern in C.PATTERNS:
            sc = generate(pattern, 12.0, DEV + 95, "dev", duration_s=900.0)
            pol = Compare()
            Simulator(sc, pol, capacity=100, warmup_s=0.0, measure_s=900.0).run()
            self.assertGreater(len(pol.rows), 100)
            for full, ce, cc, k, kc in pol.rows:
                self.assertFalse(full)
                self.assertEqual(ce, cc)
                self.assertEqual(k, kc)
            r1 = Simulator(sc, ETA(1.0), capacity=100, record_decisions=True).run()
            r2 = Simulator(sc, CapacityETA(1.0), capacity=100, record_decisions=True).run()
            self.assertEqual(r1.decisions, r2.decisions, pattern)

    def test_identical_costs_where_no_full_projected(self):
        """정원 8, 고부하: 예측 중 만차 판단이 없었던 차는 비용이 ETA와 정확히 같다."""
        n_full = 0
        for pattern in C.PATTERNS:
            sc = generate(pattern, 13.0, DEV + 96, "dev", duration_s=900.0)
            pol = Compare()
            Simulator(sc, pol, warmup_s=0.0, measure_s=900.0).run()
            for full, ce, cc, _, _ in pol.rows:
                if full:
                    n_full += 1
                else:
                    self.assertEqual(ce, cc)
        self.assertGreater(n_full, 0)                         # 만차 경로가 실제로 시험됨


class FullCounter(CapacityETA):
    def reset(self):
        super().reset()
        self.n_full = 0

    def assign(self, obs):
        k = super().assign(obs)
        self.n_full += any(x["with_new"].full_seen or x["base"].full_seen for x in self.last)
        return k


class TestFutureAndInvariants(unittest.TestCase):
    def test_decisions_independent_of_future(self):
        tau, n_full = 600.0, 0
        for pattern in C.PATTERNS:
            base = generate(pattern, 13.0, DEV + 97, "dev", duration_s=1200.0)
            other = generate(pattern, 13.0, DEV + 98, "dev", duration_s=1200.0)
            past = [p for p in base.passengers if p.t < tau]
            fut = [p.__class__(len(past) + i, p.t, p.origin, p.dest)
                   for i, p in enumerate(q for q in other.passengers if q.t >= tau)]
            alt = Scenario(pattern, base.rate_per_min, None, "dev", tuple(past + fut))
            pol = FullCounter(1.0)
            d1 = [d for d in Simulator(base, pol, record_decisions=True).run().decisions if d[0] < tau]
            n_full += pol.n_full
            d2 = [d for d in Simulator(alt, FullCounter(1.0), record_decisions=True).run().decisions if d[0] < tau]
            self.assertGreater(len(d1), 10)
            self.assertEqual(d1, d2, pattern)
        self.assertGreater(n_full, 0)

    def test_invariants_hold(self):
        """검증기(check=True) 아래 고부하 운행이 오류 없이 끝나고 미하차가 없다."""
        for pattern in C.PATTERNS:
            sc = generate(pattern, 13.0, DEV + 99, "dev", duration_s=900.0)
            r = Simulator(sc, CapacityETA(1.0), warmup_s=0.0, measure_s=900.0).run()
            self.assertEqual(r.unfinished, 0, pattern)
            self.assertGreater(r.n_decisions, 50)


if __name__ == "__main__":
    unittest.main()
