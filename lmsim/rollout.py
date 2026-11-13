"""Rollout 교사 정책 (설계 고정값: K=16, H=120초, 이후 결정 ETA(w 고정), 동률 0.5초 -> ETA 선택).

입력은 Observation 하나뿐이다. 실제 시뮬레이터·실제 승객 목록에는 접근하지 않는다.

관측 불가 정보에 대한 가정 (가상 세계 생성 규칙, v2: 2026-11-09 진단 후 수정):
  G1 대기 인원 (v2, b안): 배정된 층 호출 (f, d)마다
     - 호출을 등록한 첫 승객 1명, 도착 시각 = 등록 시각 t_reg.
     - 추가 인원 N ~ Poisson(lambda_fd x (now - t_reg)).
       lambda_fd = 추정 도착률 x 학습 분포의 P(출발 = f, 방향 = d).
       추가 승객 도착 시각은 (t_reg, now] 구간에서 균등 추출 후 정렬 (푸아송 과정의 조건부 성질).
       기대값 1 + lambda_fd x 경과시간은 expected_waiting()으로 따로 제공한다 (진단용).
     - 새 호출: 경과 0초이므로 정확히 1명, 도착 시각 = now.
     - 재등록 호출(만차 잔류): 같은 규칙 (등록 시각부터 경과분만 추가하므로 탑승자를 중복 생성하지 않음).
  G2 대기 승객 목적지: 패턴의 학습용 출발-목적 분포에서 (출발층 = 호출층, 방향 = 호출 방향)으로
     조건부 표본 추출.
  G3 탑승객 목적지 (v2): 현재 층 f, 카 호출 CC (현재 층 카 호출은 문을 열 때 지워짐).
     - 하차 진행 중(DWELL, xfer_kind = alight): 그 1명은 t_action_end에 내리므로 가상 탑승객에서 제외한다.
     - 하차 단계 = (OPENING이고 stopped_for_car_call) 또는 (DWELL이고 xfer_kind = alight).
       이 단계에서 탑승객 목적지는 CC ∪ {f} 안에 있다.
     - OPENING이고 stopped_for_car_call이면 f 하차자를 최소 1명 둔다 (그 층 카 호출이 있었으므로).
     - CC 층마다 1명씩 둔다.
     - 남는 인원은 하차 단계면 CC ∪ {f}, 아니면 CC에서 균등 추출한다.
       (남는 인원 전원을 f 하차로 가정하지 않는다.)
     - 탑승 진행 중(xfer_kind = board): 진행 중 탑승자 1명은 카 호출이 아직 없으므로,
       (f, 서비스 방향) 조건부 학습 분포에서 목적지를 추출한다.
  G4 미래 도착: (now, now+H] 구간의 푸아송 과정.
     추정 도착률 = (최근 10분 탑승 인원 + 미처리 층 호출 수) / max(관측 창 길이, 60초).
     출발-목적은 패턴의 학습용 분포를 따른다.
  G5 승하차 중(DWELL)인 차: 진행 중인 1명 처리가 t_action_end에 끝난 뒤, 다음 처리를 판단한다.
     진행 중 하차자는 G3에서 제외하고, 진행 중 탑승자는 탑승객으로 포함한다.
     (실제 상태를 넣은 재현 검사에서 실제 운행과 정확히 일치.)
  G6 난수: derive_rng("ROLLOUT", 교사 시드, 결정 번호, k). 시나리오 생성 난수와 이름공간이 분리된다.
     같은 k의 가상 세계를 후보 A와 B에 똑같이 적용한다 (공통 난수).
비용: 가상 세계 모든 대기·미래 승객의 [now, now+H] 구간 대기시간 합.
     H까지 탑승하지 못하면 H에서 잘라서 계산. K개 평균을 비교한다.
"""
from __future__ import annotations

import hashlib
import math
import statistics
import time as _time
from collections import deque
from dataclasses import dataclass

from . import config as C
from .policies import ETA
from .scenario import PassengerSpec, Scenario, _draw_od, derive_rng
from .sim import (CLOSING, DWELL, EV_ARRIVAL, EV_CLOSED, EV_FLOOR, EV_OPENED, IDLE, MOVING,
                  ONBOARD, OPENING, WAITING, Simulator)

K_DEFAULT = 16
H_DEFAULT = 120.0
TIE_S = 0.5
MIN_RATE_WINDOW_S = 60.0


def _od_table(pattern: str) -> dict:
    """학습용 분포의 (출발, 목적) 확률표."""
    F = C.FLOORS
    fl, tl, it = C.OD_SHARES[pattern]
    tab = {}
    for u in range(2, F + 1):
        tab[(1, u)] = tab.get((1, u), 0.0) + fl / (F - 1)
        tab[(u, 1)] = tab.get((u, 1), 0.0) + tl / (F - 1)
        for v in range(2, F + 1):
            if v != u:
                tab[(u, v)] = tab.get((u, v), 0.0) + it / ((F - 1) * (F - 2))
    return tab


_OD = {p: _od_table(p) for p in C.PATTERNS}


def sample_dest(rng, pattern: str, origin: int, direction: int) -> int:
    cands = [(d, w) for (o, d), w in _OD[pattern].items()
             if o == origin and (d - origin) * direction > 0]
    if not cands:   # 학습 분포에서 확률 0인 조합: 해당 방향 층 균등
        floors = [f for f in range(1, C.FLOORS + 1) if (f - origin) * direction > 0]
        if not floors:
            floors = [f for f in range(1, C.FLOORS + 1) if f != origin]
        return floors[int(rng.random() * len(floors))]
    tot = sum(w for _, w in cands)
    u, acc = rng.random() * tot, 0.0
    for d, w in cands:
        acc += w
        if u < acc:
            return d
    return cands[-1][0]


@dataclass(frozen=True)
class World:
    waiting: tuple      # ((t_arrive, origin, dest), ...)
    onboard: tuple      # ((car_idx, dest), ...)
    future: tuple       # ((t, origin, dest), ...)

    def digest(self) -> str:
        return hashlib.sha256(repr((self.waiting, self.onboard, self.future)).encode()).hexdigest()[:16]


def estimated_rate_per_s(obs) -> float:
    n_open = len(obs.hall_calls)
    return (obs.boardings_recent + n_open) / max(obs.recent_window_s, MIN_RATE_WINDOW_S)


def p_origin_dir(pattern: str, f: int, d: int) -> float:
    return sum(w for (o, x), w in _OD[pattern].items() if o == f and (x - o) * d > 0)


def expected_waiting(obs) -> dict:
    """G1 기대값 (진단용): {(f, d): 1 + lambda_fd x 경과시간}."""
    lam = estimated_rate_per_s(obs)
    return {(f, d): 1.0 + (0.0 if (f, d) == obs.new_call else
                           lam * p_origin_dir(obs.pattern, f, d) * (obs.time - t_reg))
            for f, d, t_reg, _ in obs.hall_calls}


def _poisson(rng, mean: float) -> int:
    n, s = 0, -math.log(1.0 - rng.random())
    while s <= mean:
        n += 1
        s += -math.log(1.0 - rng.random())
    return n


def onboard_dests(c, rng, pattern: str) -> list:
    """G3 v2: 한 차의 가상 탑승객 목적지 목록."""
    f, calls = c.floor, sorted(c.car_calls)
    n = c.load
    alighting_now = c.phase == DWELL and c.xfer_kind == "alight"
    if alighting_now:
        n -= 1                                       # G5: 진행 중 하차자 제외
    alight_phase = alighting_now or (c.phase == OPENING and c.stopped_for_car_call)
    dests = []
    if c.phase == OPENING and c.stopped_for_car_call and n > len(calls):
        dests.append(f)                              # 최소 1명은 이 층 하차
    dests += calls[:max(0, n - len(dests))]
    boarder = c.phase == DWELL and c.xfer_kind == "board"
    pool = calls + ([f] if alight_phase else [])
    d_serv = (c.serve_dir if c.phase in (OPENING, DWELL, CLOSING) else c.direction) or 1
    while len(dests) < n:
        if boarder:                                  # 진행 중 탑승자: 카 호출 미등록
            dests.append(sample_dest(rng, pattern, f, d_serv))
            boarder = False
        elif pool:
            dests.append(pool[int(rng.random() * len(pool))])
        else:
            dests.append(sample_dest(rng, pattern, f, d_serv))
    return dests


def sample_world(obs, rng, horizon: float) -> World:
    pat = obs.pattern
    lam = estimated_rate_per_s(obs)
    waiting = []
    for f, d, t_reg, car in obs.hall_calls:                     # G1 v2, G2
        if (f, d) == obs.new_call:
            waiting.append((obs.time, f, sample_dest(rng, pat, f, d)))
            continue
        waiting.append((t_reg, f, sample_dest(rng, pat, f, d)))
        elapsed = obs.time - t_reg
        n_extra = _poisson(rng, lam * p_origin_dir(pat, f, d) * elapsed) if elapsed > 0 else 0
        ts = sorted(t_reg + (1.0 - rng.random()) * elapsed for _ in range(n_extra))
        waiting += [(t, f, sample_dest(rng, pat, f, d)) for t in ts]
    onboard = []
    for c in obs.cars:                                         # G3 v2
        onboard += [(c.idx, x) for x in onboard_dests(c, rng, pat)]
    lam = estimated_rate_per_s(obs)                            # G4
    future, t = [], obs.time
    if lam > 0:
        while True:
            t += -math.log(1.0 - rng.random()) / lam
            if t > obs.time + horizon:
                break
            o, d = _draw_od(rng, pat)
            future.append((t, o, d))
    return World(tuple(waiting), tuple(onboard), tuple(future))


def build_virtual(obs, world: World, cand: int, base_w: float, check: bool = False) -> Simulator:
    """관측 + 가상 세계로 독립된 시뮬레이터를 만든다. 실제 시뮬레이터와 객체를 공유하지 않는다."""
    specs = [PassengerSpec(i, t, o, d) for i, (t, o, d) in enumerate(world.waiting)]
    n_w = len(specs)
    floors = [c.floor for c in obs.cars]
    for j, (ci, d) in enumerate(world.onboard):
        specs.append(PassengerSpec(n_w + j, obs.time, floors[ci], d))
    n_wo = len(specs)
    for j, (t, o, d) in enumerate(world.future):
        specs.append(PassengerSpec(n_wo + j, t, o, d))
    sc = Scenario(obs.pattern, 0.0, None, "virtual", tuple(specs))
    sim = Simulator(sc, ETA(base_w), n_cars=len(obs.cars), init_floors=floors,
                    capacity=obs.cars[0].capacity, check=check,
                    warmup_s=0.0, measure_s=0.0, drain_cap_s=0.0)
    sim.now = sim.last_t = obs.time
    for i in range(n_w):                                       # 대기 승객
        p = sim.pax[i]
        p.state = WAITING
        sim.waiting.setdefault((p.origin, p.direction), deque()).append(i)
    extra_calls = {i: set() for i in range(len(obs.cars))}
    for j, (ci, d) in enumerate(world.onboard):                # 탑승객
        p = sim.pax[n_w + j]
        p.state, p.car = ONBOARD, ci
        sim.cars[ci].onboard.append(n_w + j)
        if d != floors[ci]:
            extra_calls[ci].add(d)
    sim.n_arrived = n_wo
    for f, d, t_reg, car in obs.hall_calls:                    # 기존 배정 + 후보 배정
        owner = cand if (f, d) == obs.new_call else car
        sim.hall_calls[(f, d)] = {"t": t_reg, "car": owner}
        sim.cars[owner].assigned.add((f, d))
    for co, car in zip(obs.cars, sim.cars):                    # 차 상태
        car.direction, car.serve_dir = co.direction, co.serve_dir
        car.car_calls = set(co.car_calls) | extra_calls[co.idx]
        if co.phase == MOVING:
            car.phase, car.door, car.next_floor = MOVING, "CLOSED", co.next_floor
            sim._push_car(car, co.t_action_end, EV_FLOOR)
        elif co.phase in (OPENING, DWELL):                     # G5
            car.phase, car.door = OPENING, "OPENING"
            sim._push_car(car, co.t_action_end, EV_OPENED)
        elif co.phase == CLOSING:
            car.phase, car.door = CLOSING, "CLOSING"
            sim._push_car(car, co.t_action_end, EV_CLOSED)
    for p in sim.pax[n_wo:]:                                   # 미래 도착
        sim._push(p.t_arrive, EV_ARRIVAL, p.pid)
    for car in sim.cars:
        if car.phase == IDLE and car.assigned:
            sim._decide(car)
    return sim


def rollout_cost(obs, world: World, cand: int, base_w: float, horizon: float,
                 check: bool = False) -> float:
    sim = build_virtual(obs, world, cand, base_w, check)
    t_end = obs.time + horizon
    sim.step_until(t_end)
    n_onb_start = len(world.waiting)
    n_onb_end = n_onb_start + len(world.onboard)
    cost = 0.0
    for p in sim.pax:
        if n_onb_start <= p.pid < n_onb_end or p.t_arrive > t_end:
            continue
        stop = p.t_board_start if p.t_board_start is not None else t_end
        cost += max(0.0, min(stop, t_end) - max(p.t_arrive, obs.time))
    return cost


class Rollout:
    def __init__(self, K: int = K_DEFAULT, H: float = H_DEFAULT, base_w: float | None = None,
                 seed: int = 0, tie_s: float = TIE_S, check_virtual: bool = False, trace: bool = False):
        if base_w is None:
            from .cells import load_eta_w
            base_w = load_eta_w()
        self.K, self.H, self.base_w, self.seed, self.tie_s = K, H, base_w, seed, tie_s
        self.check_virtual, self.trace = check_virtual, trace
        self.name = f"rollout_K{K}_H{H:g}"
        self.reset()

    def reset(self):
        self._dec = 0
        self.log = []          # 결정별 (시각, eta선택, 최종선택, 비용들, 분류 agree|tie|override, 초)
        self.world_trace = []  # trace=True: (결정번호, k, 후보, world digest)

    def costs(self, obs):
        worlds = [sample_world(obs, derive_rng("ROLLOUT", self.seed, self._dec, k), self.H)
                  for k in range(self.K)]
        out = []
        for c in range(len(obs.cars)):
            vals = []
            for k, w in enumerate(worlds):
                if self.trace:
                    self.world_trace.append((self._dec, k, c, w.digest()))
                vals.append(rollout_cost(obs, w, c, self.base_w, self.H, self.check_virtual))
            out.append(statistics.fmean(vals))
        return out

    def assign(self, obs):
        t0 = _time.perf_counter()
        eta_choice = ETA(self.base_w).assign(obs)
        cs = self.costs(obs)
        # 비용이 정확히 같으면 ETA 선택을 최선으로 본다.
        best = min(range(len(cs)), key=lambda i: (cs[i], i != eta_choice, i))
        if best == eta_choice:
            category, choice = "agree", eta_choice      # 최선 = ETA
        elif cs[eta_choice] - cs[best] < self.tie_s:
            category, choice = "tie", eta_choice        # 최선 != ETA, 차이 < 0.5초 -> ETA
        else:
            category, choice = "override", best         # Rollout이 다른 차 선택
        self.log.append((obs.time, eta_choice, choice, tuple(cs), category, _time.perf_counter() - t0))
        self._dec += 1
        return choice
