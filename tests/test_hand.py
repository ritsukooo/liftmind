"""손계산 시나리오. 이동시간 = 0.5(출발 1회) + 1.5 x 층간 구간 수. 1층->5층 = 구간 4개 = 6.5초."""
import unittest

from lmsim import config as C
from lmsim.policies import project
from lmsim.scenario import from_list
from lmsim.sim import DONE, Simulator


class Fixed:
    """테스트용: 지정 차에 배정 (기본 0번)."""
    name = "fixed"

    def __init__(self, car=0, table=None):
        self.car, self.table, self.obs_log = car, table or {}, []

    def reset(self):
        pass

    def assign(self, obs):
        self.obs_log.append(obs)
        return self.table.get(obs.new_call, self.car)


def sim_run(items, floors=(1, 10), policy=None, **kw):
    s = Simulator(from_list(items), policy or Fixed(), init_floors=list(floors),
                  warmup_s=0.0, measure_s=1e6, drain_cap_s=1000.0, record_decisions=True, **kw)
    res = s.run()
    return s, res


class TestTravelDefinition(unittest.TestCase):
    def test_segments(self):
        self.assertEqual(C.travel_time(4), 6.5)   # 1 -> 5
        self.assertEqual(C.travel_time(1), 2.0)
        self.assertEqual(C.travel_time(9), 14.0)  # 1 -> 10


class TestHand(unittest.TestCase):
    def test_h1_single_call(self):
        # 대기 = 이동 6.5 + 문열림 2.0 = 8.5 / 탑승 완료 9.5, 닫힘 11.5, 5->8(3구간) 5.0 -> 16.5,
        # 문열림 18.5, 하차 완료 19.5
        s, r = sim_run([(0, 5, 8)])
        p = s.pax[0]
        self.assertEqual(p.t_board_start, 8.5)
        self.assertEqual(p.t_board_done, 9.5)
        self.assertEqual(p.t_alight_done, 19.5)
        self.assertEqual(r.metrics["mean_wait"], 8.5)
        self.assertEqual(r.metrics["mean_ride"], 10.0)
        self.assertEqual(s.cars[0].segments, 7)
        self.assertEqual(r.n_decisions, 1)

    def test_h2_car_at_same_floor(self):
        s, _ = sim_run([(0, 3, 1)], floors=(3, 10))
        p = s.pax[0]
        self.assertEqual(p.t_board_start, 2.0)       # 문열림만
        self.assertEqual(p.t_alight_done, 11.5)      # 닫힘 5.0, 3->1(2구간) 3.5, 열림 2.0, 하차 1.0

    def test_h3_join_during_opening(self):
        s, r = sim_run([(0, 1, 4), (1.0, 1, 6)])
        a, b = s.pax
        self.assertEqual((a.t_board_start, b.t_board_start), (2.0, 3.0))
        self.assertEqual(b.t_board_start - b.t_arrive, 2.0)
        self.assertEqual(a.t_alight_done, 14.0)
        self.assertEqual(b.t_alight_done, 22.5)
        self.assertEqual(r.n_decisions, 1)            # 두 번째 승객은 합류, 새 결정 없음

    def test_h4_capacity_reregister(self):
        s, r = sim_run([(0, 1, 10)] * 9)
        waits = [p.t_board_start for p in s.pax]
        self.assertEqual(waits[:8], [2.0 + i for i in range(8)])
        # 만차 출발 12.0 -> 10층 26.0, 하차 8명 28~36, 닫힘 38, 하강 14.0 -> 52, 열림 54
        self.assertEqual(waits[8], 54.0)
        self.assertEqual(s.pax[8].t_alight_done, 74.0)
        self.assertEqual(r.n_decisions, 2)            # 최초 + 만차 재호출
        self.assertTrue(all(p.state == DONE for p in s.pax))

    def test_h5_collective_pickup_on_the_way(self):
        s, _ = sim_run([(0, 5, 2), (0.5, 3, 4)])
        down, up = s.pax
        self.assertEqual(up.t_board_start, 5.5)       # 상행 중 3층 정차
        self.assertEqual(up.t_alight_done, 13.5)
        self.assertEqual(down.t_board_start, 19.5)    # 4층 하차 후 5층 하행 호출
        self.assertEqual(down.t_alight_done, 30.5)

    def test_h6_other_car_answers_call(self):
        pol = Fixed(table={(1, 1): 0, (4, 1): 1})
        s, _ = sim_run([(0, 1, 4), (5.0, 4, 9)], policy=pol)
        p0, p1 = s.pax
        self.assertEqual(p1.car, 0)                   # 1번 차에 배정됐지만 0번 차가 먼저 응답
        self.assertEqual(p1.t_board_start, 13.0)
        self.assertEqual(p1.t_alight_done, 27.0)
        self.assertEqual(s.cars[1].floor, 6)          # 1번 차는 목표 소멸 후 6층에서 정지
        self.assertEqual(s.cars[1].phase, "IDLE")

    def test_eta_projection_matches_sim(self):
        pol = Fixed()
        s, _ = sim_run([(0, 5, 8)], policy=pol)
        obs = pol.obs_log[0]
        eta = project(obs.cars[0], obs.time, {obs.new_call})
        self.assertEqual(eta[(5, 1)], s.pax[0].t_board_start)


if __name__ == "__main__":
    unittest.main()
