"""가상 세계 생성 v2 회귀 테스트: G5 하차 중 처리, G3 혼합 목적지, G1 대기 인원 추정, 재현 일치."""
import math
import statistics
import unittest

from lmsim import config as C
from lmsim.observation import CarObs, Observation
from lmsim.policies import ETA
from lmsim.rollout import (World, build_virtual, expected_waiting, p_origin_dir, rollout_cost,
                           sample_world)
from lmsim.scenario import derive_rng, from_list, generate
from lmsim.sim import Simulator

DEV = C.SEED_RANGES["dev"][0]
H = 120.0


class Cap:
    """결정 시점 관측과 (테스트 비교용) 실제 상태를 기록. 정책 입력은 관측뿐."""
    name = "cap"

    def __init__(self, table=None, inner=None):
        self.table, self.inner, self.rec, self.sim = table or {}, inner, [], None

    def reset(self):
        pass

    def assign(self, obs):
        s = self.sim
        tw, tw_pids = [], []
        for q in s.waiting.values():
            for pid in q:
                p = s.pax[pid]
                tw.append((p.t_arrive, p.origin, p.dest))
                tw_pids.append(pid)
        on = tuple((c.idx, s.pax[pid].dest) for c in s.cars for pid in c.onboard
                   if not (c.xfer and c.xfer[0] == "alight" and c.xfer[1] == pid))
        k = self.table.get(obs.new_call, 0) if self.inner is None else self.inner.assign(obs)
        self.rec.append(dict(obs=obs, k=k, tw=tuple(tw), tw_pids=tw_pids, on=on))
        return k


def capture(items, table=None, floors=(1, 10), capacity=C.CAPACITY):
    cap = Cap(table)
    s = Simulator(from_list(items), cap, init_floors=list(floors), warmup_s=0, measure_s=1e6,
                  capacity=capacity)
    cap.sim = s
    s.run()
    return s, cap


def rec_for(cap, call):
    return [r for r in cap.rec if r["obs"].new_call == call][0]


def onboard_of(world, car):
    return sorted(d for c, d in world.onboard if c == car)


class TestAlightingInProgress(unittest.TestCase):
    """P0(1->3) 하차 10.5-11.5 중 t=11.0에 6층 하행 호출. 손계산: 0번 차 9.5초, 1번 차 8.5초."""

    def test_no_double_alight_and_no_phantom(self):
        for cand, exp in ((0, 9.5), (1, 8.5)):
            s, cap = capture([(0, 1, 3), (11.0, 6, 1)], {(6, -1): cand})
            r = rec_for(cap, (6, -1))
            c0 = r["obs"].cars[0]
            self.assertEqual((c0.phase, c0.xfer_kind, c0.stopped_for_car_call), ("DWELL", "alight", True))
            self.assertEqual(s.pax[1].t_board_start - 11.0, exp)
            for k in range(16):
                w = sample_world(r["obs"], derive_rng("t", k), H)
                self.assertEqual(onboard_of(w, 0), [])            # 진행 중 하차자 제외, 유령 없음
                cost = rollout_cost(r["obs"], World(w.waiting, w.onboard, ()), cand, 1.0, H)
                self.assertEqual(cost, exp)


class TestMixedDestinations(unittest.TestCase):
    """P0(1->3), P1(1->6), P2(1->6): 3층 카 호출 정차. 문 열림 10.5-12.5, P0 하차 12.5-13.5."""
    ITEMS = [(0, 1, 3), (0, 1, 6), (0, 1, 6)]

    def _worlds(self, t_call, n=300):
        s, cap = capture(self.ITEMS + [(t_call, 8, 1)])
        r = rec_for(cap, (8, -1))
        return r, [onboard_of(sample_world(r["obs"], derive_rng("m", t_call, k), H), 0) for k in range(n)]

    def test_opening_phase(self):
        r, ws = self._worlds(11.0)
        c0 = r["obs"].cars[0]
        self.assertEqual((c0.phase, c0.load, sorted(c0.car_calls), c0.stopped_for_car_call),
                         ("OPENING", 3, [6], True))
        for d in ws:
            self.assertEqual(len(d), 3)
            self.assertTrue(set(d) <= {3, 6})
            self.assertIn(3, d)                                   # 카 호출 정차 -> 최소 1명 하차
            self.assertIn(6, d)                                   # 다른 목적층 승객 유지
        kinds = {tuple(d) for d in ws}
        self.assertEqual(kinds, {(3, 3, 6), (3, 6, 6)})           # 남는 인원 전원 하차로 가정하지 않음

    def test_alighting_phase(self):
        r, ws = self._worlds(13.0)
        c0 = r["obs"].cars[0]
        self.assertEqual((c0.phase, c0.xfer_kind, c0.load), ("DWELL", "alight", 3))
        for d in ws:
            self.assertEqual(len(d), 2)                           # 진행 중 하차자 제외
            self.assertTrue(set(d) <= {3, 6})
            self.assertIn(6, d)
        self.assertEqual({tuple(d) for d in ws}, {(3, 6), (6, 6)})

    def test_after_alighting_no_current_floor(self):
        # t=14.6: 하차 완료 후 문 닫는 중 -> 현재 층 하차 가정 없음
        r, ws = self._worlds(14.6, n=50)
        self.assertEqual(r["obs"].cars[0].phase, "CLOSING")
        self.assertTrue(all(d == [6, 6] for d in ws))


class TestBoardingInProgress(unittest.TestCase):
    def test_boarder_destination_from_distribution(self):
        # P0(1->4) 탑승 2.0-3.0 중 t=2.5 3층 상행 호출
        s, cap = capture([(0, 1, 4), (2.5, 3, 9)], {(3, 1): 0})
        r = rec_for(cap, (3, 1))
        c0 = r["obs"].cars[0]
        self.assertEqual((c0.phase, c0.xfer_kind, c0.load, len(c0.car_calls)), ("DWELL", "board", 1, 0))
        dests = {onboard_of(sample_world(r["obs"], derive_rng("b", k), H), 0)[0] for k in range(200)}
        self.assertTrue(all(d > 1 for d in dests))                # 상행 서비스 방향
        self.assertGreater(len(dests), 3)


class TestWaitingEstimate(unittest.TestCase):
    def _obs(self):
        cars = (CarObs(0, 1, 0, "IDLE", 0, 8, frozenset(), frozenset({(5, 1)}), 0, None, None),
                CarObs(1, 10, 0, "IDLE", 0, 8, frozenset(), frozenset(), 0, None, None))
        return Observation(100.0, cars, ((3, -1, 100.0, -1), (5, 1, 40.0, 0)), (3, -1), "general",
                           boardings_recent=60, recent_window_s=100.0)

    def test_new_call_exactly_one(self):
        obs = self._obs()
        for k in range(50):
            w = sample_world(obs, derive_rng("g", k), H)
            self.assertEqual(sum(1 for t, o, d in w.waiting if o == 3 and d < 3), 1)
            self.assertIn((100.0, 3), [(t, o) for t, o, _ in w.waiting])

    def test_expected_vs_poisson_and_arrival_times(self):
        obs = self._obs()
        lam = (60 + 2) / 100.0
        exp_extra = lam * p_origin_dir("general", 5, 1) * 60.0
        self.assertAlmostEqual(expected_waiting(obs)[(5, 1)], 1 + exp_extra)
        self.assertEqual(expected_waiting(obs)[(3, -1)], 1.0)
        counts = []
        for k in range(3000):
            w = sample_world(obs, derive_rng("g", k), H)
            mine = [(t, o, d) for t, o, d in w.waiting if o == 5]
            self.assertEqual(mine[0][0], 40.0)                    # 첫 승객 = 등록 시각
            ts = [t for t, _, _ in mine[1:]]
            self.assertEqual(ts, sorted(ts))
            self.assertTrue(all(40.0 < t <= 100.0 for t in ts))   # 추가 승객은 등록 이후 도착
            self.assertTrue(all(d > 5 for _, _, d in mine))
            counts.append(len(mine) - 1)
        m = statistics.fmean(counts)
        se = math.sqrt(exp_extra / len(counts))
        self.assertLess(abs(m - exp_extra), 5 * se + 1e-9)        # 표본 평균 = 기대값
        self.assertAlmostEqual(statistics.pvariance(counts) / exp_extra, 1.0, delta=0.15)

    def test_capacity_reregistration_no_duplicates(self):
        s, cap = capture([(0, 1, 10)] * 9)
        r = [x for x in cap.rec if x["obs"].time == 10.0][0]      # 만차 출발 직전 재등록
        obs = r["obs"]
        self.assertEqual(obs.cars[0].phase, "CLOSING")
        self.assertEqual(obs.cars[0].load, 8)
        for k in range(50):
            w = sample_world(obs, derive_rng("c", k), H)
            self.assertEqual(sum(1 for _, o, _ in w.waiting if o == 1), 1)   # 실제 잔류 1명
            self.assertEqual(onboard_of(w, 0), [10] * 8)

    def test_joined_passengers_not_invented(self):
        # P1이 문 열리는 중 합류(호출 없음). t=1.5 7층 하행 호출 시점에 1층 상행 대기 승객을 만들지 않는다.
        s, cap = capture([(0, 1, 4), (1.0, 1, 6), (1.5, 7, 1)])
        r = rec_for(cap, (7, -1))
        self.assertNotIn((1, 1), [(f, d) for f, d, _, _ in r["obs"].hall_calls])
        for k in range(20):
            w = sample_world(r["obs"], derive_rng("j", k), H)
            self.assertEqual({o for _, o, _ in w.waiting}, {7})


class TestReplayEquivalence(unittest.TestCase):
    """실제 상태 + 실제 미래를 넣으면 가상 운행이 실제 운행과 정확히 일치 (엔진·G5 정합성)."""

    def test_replay(self):
        n_dec = 0
        for pat, rate in (("down_peak", 10.84), ("general", 10.84)):
            sc = generate(pat, rate, DEV + 60, "dev", duration_s=900.0)
            cap = Cap(inner=ETA(1.0))
            s = Simulator(sc, cap, warmup_s=0, measure_s=900.0)
            cap.sim = s
            s.run()
            for r in cap.rec[::2]:
                obs = r["obs"]
                t_end = obs.time + H
                fut_ids = [p.pid for p in sc.passengers if obs.time < p.t <= t_end]
                fut = tuple((sc.passengers[j].t, sc.passengers[j].origin, sc.passengers[j].dest)
                            for j in fut_ids)
                vs = build_virtual(obs, World(r["tw"], r["on"], fut), r["k"], 1.0, check=True)
                vs.step_until(t_end)
                n_w, n_o = len(r["tw"]), len(r["on"])
                pairs = list(zip(r["tw_pids"], range(n_w))) + \
                    list(zip(fut_ids, range(n_w + n_o, n_w + n_o + len(fut_ids))))
                for rp, vp in pairs:
                    a, b = s.pax[rp].t_board_start, vs.pax[vp].t_board_start
                    a = t_end if a is None or a > t_end else a
                    b = t_end if b is None or b > t_end else b
                    self.assertEqual(a, b)
                n_dec += 1
        self.assertGreater(n_dec, 80)


if __name__ == "__main__":
    unittest.main()
