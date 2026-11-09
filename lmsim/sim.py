"""최소 이벤트 기반 시뮬레이터: 10층, 엘리베이터 2대.

대기시간 = 승객 도착 -> 본인 탑승 시작.
탑승시간(ride) = 탑승 완료 -> 하차 완료.
"""
from __future__ import annotations

import heapq
import math
import time as _time
from collections import deque
from dataclasses import dataclass, field

from . import config as C
from . import motion as M
from .observation import CarObs, Observation
from .validate import InvariantError, check_state, final_check

# 차 상태
IDLE, MOVING, OPENING, DWELL, CLOSING = "IDLE", "MOVING", "OPENING", "DWELL", "CLOSING"
# 승객 상태
CREATED, WAITING, ONBOARD, DONE = 0, 1, 2, 3
# 이벤트
EV_ARRIVAL, EV_FLOOR, EV_OPENED, EV_XFER, EV_CLOSED = range(5)
RECENT_WINDOW_S = 600.0   # 관측 도착률 추정 창 (최근 10분)


class Passenger:
    __slots__ = ("pid", "t_arrive", "origin", "dest", "direction", "state",
                 "t_board_start", "t_board_done", "t_alight_done", "car")

    def __init__(self, spec):
        self.pid, self.t_arrive, self.origin, self.dest = spec.pid, spec.t, spec.origin, spec.dest
        self.direction = M.UP if spec.dest > spec.origin else M.DOWN
        self.state = CREATED
        self.t_board_start = self.t_board_done = self.t_alight_done = None
        self.car = None


class Car:
    def __init__(self, idx, floor):
        self.idx = idx
        self.floor = floor
        self.direction = 0
        self.phase = IDLE
        self.door = "CLOSED"
        self.onboard: list[int] = []
        self.car_calls: set[int] = set()
        self.assigned: set[tuple] = set()
        self.serve_dir = 0
        self.next_floor = None
        self.t_action_end = None
        self.pending = 0          # 대기 중인 자기 이벤트 수 (0 또는 1)
        self.xfer = None          # ("alight"|"board", pid)
        self.stop_cc = False      # 현재 정차가 카 호출 때문인지 (문 열기 시작 시 기록)
        self.segments = 0
        self.stops = 0


@dataclass
class Result:
    policy: str
    pattern: str
    rate_per_min: float
    seed: object
    scenario_digest: str
    n_passengers: int
    n_measured: int
    unfinished: int
    metrics: dict
    little: dict
    decisions: list = field(default_factory=list)
    n_decisions: int = 0
    n_events: int = 0
    wall_s: float = 0.0
    policy_s: float = 0.0
    end_time: float = 0.0


class Simulator:
    def __init__(self, scenario, policy, n_cars=C.N_CARS, init_floors=None,
                 capacity=C.CAPACITY, check=True, record_decisions=False,
                 warmup_s=C.WARMUP_S, measure_s=C.MEASURE_S, drain_cap_s=C.DRAIN_CAP_S):
        self.sc = scenario
        self.policy = policy
        self.capacity = capacity
        self.check = check
        self.record = record_decisions
        self.warmup_s, self.measure_s = warmup_s, measure_s
        arrivals_end = max((p.t for p in scenario.passengers), default=0.0)
        self.t_hard_end = max(arrivals_end, warmup_s + measure_s) + drain_cap_s
        floors = init_floors or [1] * n_cars
        self.cars = [Car(i, f) for i, f in enumerate(floors)]
        self.pax = [Passenger(s) for s in scenario.passengers]
        self.waiting: dict[tuple, deque] = {}
        self.hall_calls: dict[tuple, dict] = {}
        self.now = 0.0
        self.last_t = 0.0
        self.n_arrived = 0
        self.n_done = 0
        self._q: list = []
        self._seq = 0
        self.decisions: list = []
        self.n_decisions = 0
        self.policy_s = 0.0
        self.n_events = 0
        self._board_times: deque = deque()   # 하중 센서로 관측 가능한 탑승 시각

    # ------------------------------------------------------------ 이벤트
    def _push(self, t, ev, ref):
        heapq.heappush(self._q, (t, self._seq, ev, ref))
        self._seq += 1

    def _push_car(self, car, t, ev):
        if car.pending:
            raise InvariantError(f"car {car.idx}: second pending event at t={self.now}")
        car.pending = 1
        car.t_action_end = t
        self._push(t, ev, car.idx)

    def run(self) -> Result:
        t0 = _time.perf_counter()
        if hasattr(self.policy, "reset"):
            self.policy.reset()
        for p in self.pax:
            self._push(p.t_arrive, EV_ARRIVAL, p.pid)
        self.step_until(self.t_hard_end)
        wall = _time.perf_counter() - t0
        res = self._result(wall)
        if self.check:
            final_check(self, res)
        return res

    def step_until(self, t_end: float) -> None:
        """시각 t_end 이하의 이벤트를 모두 처리 (Rollout 가상 시뮬레이션도 사용)."""
        while self._q and self._q[0][0] <= t_end:
            t, _, ev, ref = heapq.heappop(self._q)
            self.now = t
            if ev == EV_ARRIVAL:
                self._on_arrival(self.pax[ref])
            else:
                car = self.cars[ref]
                car.pending = 0
                if ev == EV_FLOOR:
                    self._on_floor(car)
                elif ev == EV_OPENED:
                    self._on_opened(car)
                elif ev == EV_XFER:
                    self._on_xfer_done(car)
                elif ev == EV_CLOSED:
                    self._on_closed(car)
            self.n_events += 1
            if self.check:
                check_state(self)
            self.last_t = self.now

    # ------------------------------------------------------------ 승객 도착
    def _on_arrival(self, p):
        self._transition(p, CREATED, WAITING)
        self.n_arrived += 1
        key = (p.origin, p.direction)
        self.waiting.setdefault(key, deque()).append(p.pid)
        for car in self.cars:   # 이 층에서 같은 방향으로 문을 열고 있는 차가 있으면 합류
            if car.floor == p.origin and car.phase in (OPENING, DWELL) and car.serve_dir == p.direction:
                return
        if key in self.hall_calls:
            return
        self._register_call(key)

    def _register_call(self, key):
        self.hall_calls[key] = {"t": self.now, "car": None}
        obs = self.observe(key)
        ts = _time.perf_counter()
        k = self.policy.assign(obs)
        self.policy_s += _time.perf_counter() - ts
        if not (isinstance(k, int) and 0 <= k < len(self.cars)):
            raise InvariantError(f"policy returned invalid car {k!r}")
        self.hall_calls[key]["car"] = k
        car = self.cars[k]
        car.assigned.add(key)
        self.n_decisions += 1
        if self.record:
            self.decisions.append((self.now, key, k))
        if car.phase == IDLE:
            self._decide(car)

    # ------------------------------------------------------------ 차 동작
    def _full(self, car):
        return len(car.onboard) >= self.capacity

    def _decide(self, car):
        act = M.decide_at_rest(car.floor, car.direction, car.car_calls, car.assigned, self._full(car))
        if act[0] == "idle":
            car.phase, car.direction, car.next_floor, car.t_action_end = IDLE, 0, None, None
        elif act[0] == "open":
            car.direction = act[1]
            self._begin_open(car, act[1])
        else:
            car.direction = act[1]
            car.phase = MOVING
            car.next_floor = car.floor + act[1]
            self._push_car(car, self.now + C.START_OVERHEAD + C.SEG_TIME, EV_FLOOR)

    def _on_floor(self, car):
        car.floor = car.next_floor
        car.segments += 1
        d, full = car.direction, self._full(car)
        if M.should_stop(car.floor, d, car.car_calls, car.assigned, full):
            sd = M.serve_dir_on_stop(car.floor, d, car.car_calls, car.assigned, full)
            car.direction = sd
            car.next_floor = None
            self._begin_open(car, sd)
        elif M.has_ahead(car.floor, d, M.targets(car.car_calls, car.assigned, full)):
            car.next_floor = car.floor + d
            self._push_car(car, self.now + C.SEG_TIME, EV_FLOOR)
        else:
            car.next_floor = None
            car.phase = IDLE
            self._decide(car)

    def _begin_open(self, car, sd):
        car.serve_dir = sd
        car.phase, car.door = OPENING, "OPENING"
        car.stops += 1
        key = (car.floor, sd)
        hc = self.hall_calls.pop(key, None)
        if hc is not None:                      # 어느 차든 문을 열면 해당 호출 응답
            self.cars[hc["car"]].assigned.discard(key)
        car.stop_cc = car.floor in car.car_calls
        car.car_calls.discard(car.floor)
        self._push_car(car, self.now + C.DOOR_OPEN, EV_OPENED)

    def _on_opened(self, car):
        car.phase, car.door = DWELL, "OPEN"
        self._next_xfer(car)

    def _next_xfer(self, car):
        for pid in car.onboard:
            if self.pax[pid].dest == car.floor:
                car.xfer = ("alight", pid)
                self._push_car(car, self.now + C.ALIGHT_TIME, EV_XFER)
                return
        q = self.waiting.get((car.floor, car.serve_dir))
        if q and not self._full(car):
            pid = q.popleft()
            p = self.pax[pid]
            if p.origin != car.floor or p.direction != car.serve_dir or car.door != "OPEN":
                raise InvariantError(f"bad boarding pid={pid}")
            self._transition(p, WAITING, ONBOARD)
            p.t_board_start, p.car = self.now, car.idx
            self._board_times.append(self.now)
            car.onboard.append(pid)
            car.xfer = ("board", pid)
            self._push_car(car, self.now + C.BOARD_TIME, EV_XFER)
            return
        car.xfer = None
        car.phase, car.door = CLOSING, "CLOSING"
        self._push_car(car, self.now + C.DOOR_CLOSE, EV_CLOSED)
        key = (car.floor, car.serve_dir)
        if q and key not in self.hall_calls:     # 만차로 남은 승객: 호출 재등록
            self._register_call(key)

    def _on_xfer_done(self, car):
        kind, pid = car.xfer
        p = self.pax[pid]
        if kind == "alight":
            if p.dest != car.floor:
                raise InvariantError(f"alight at wrong floor pid={pid}")
            car.onboard.remove(pid)
            self._transition(p, ONBOARD, DONE)
            p.t_alight_done = self.now
            self.n_done += 1
        else:
            p.t_board_done = self.now
            car.car_calls.add(p.dest)
        car.xfer = None
        self._next_xfer(car)

    def _on_closed(self, car):
        car.door = "CLOSED"
        car.phase = IDLE
        self._decide(car)

    # ------------------------------------------------------------ 기타
    @staticmethod
    def _transition(p, a, b):
        if p.state != a:
            raise InvariantError(f"pid {p.pid}: transition {a}->{b} from state {p.state}")
        p.state = b

    def observe(self, new_call) -> Observation:
        cars = tuple(
            CarObs(c.idx, c.floor, c.direction, c.phase, len(c.onboard), self.capacity,
                   frozenset(c.car_calls), frozenset(c.assigned), c.serve_dir,
                   c.next_floor, c.t_action_end,
                   xfer_kind=c.xfer[0] if c.xfer else None,
                   stopped_for_car_call=c.stop_cc if c.phase in (OPENING, DWELL) else False)
            for c in self.cars)
        hcs = tuple(sorted((f, d, v["t"], v["car"] if v["car"] is not None else -1)
                           for (f, d), v in self.hall_calls.items()))
        bt = self._board_times
        while bt and bt[0] <= self.now - RECENT_WINDOW_S:
            bt.popleft()
        return Observation(self.now, cars, hcs, new_call, self.sc.pattern,
                           boardings_recent=len(bt),
                           recent_window_s=min(RECENT_WINDOW_S, self.now))

    def _result(self, wall) -> Result:
        lo, hi = self.warmup_s, self.warmup_s + self.measure_s
        meas = [p for p in self.pax if lo <= p.t_arrive < hi]
        fin = [p for p in meas if p.state == DONE]
        waits = sorted(p.t_board_start - p.t_arrive for p in fin)
        rides = [p.t_alight_done - p.t_board_done for p in fin]
        n = len(waits)

        def mean(x):
            return sum(x) / len(x) if x else float("nan")

        metrics = {
            "mean_wait": mean(waits),
            "p95_wait": waits[max(0, math.ceil(0.95 * n) - 1)] if n else float("nan"),
            "frac_wait_gt60": sum(w > 60 for w in waits) / n if n else float("nan"),
            "mean_ride": mean(rides),
            "mean_journey": mean([p.t_alight_done - p.t_arrive for p in fin]),
            "segments": sum(c.segments for c in self.cars),
            "stops": sum(c.stops for c in self.cars),
        }
        # 리틀의 법칙 (진단 전용): 측정 구간 평균 대기 인원 vs 도착률 x 평균 대기
        T = hi - lo
        area = 0.0
        for p in self.pax:
            if p.state == CREATED:
                continue
            end = p.t_board_start if p.t_board_start is not None else self.now
            area += max(0.0, min(end, hi) - max(p.t_arrive, lo))
        L, lam = area / T, len(meas) / T
        little = {"L": L, "lambda_W": lam * metrics["mean_wait"] if n else float("nan")}
        little["ratio"] = L / little["lambda_W"] if n and little["lambda_W"] > 0 else float("nan")
        return Result(getattr(self.policy, "name", type(self.policy).__name__), self.sc.pattern,
                      self.sc.rate_per_min, self.sc.seed, self.sc.digest(), len(self.pax), len(meas),
                      len(meas) - len(fin), metrics, little, self.decisions, self.n_decisions,
                      self.n_events, wall, self.policy_s, self.now)


def run(scenario, policy, **kw) -> Result:
    return Simulator(scenario, policy, **kw).run()
