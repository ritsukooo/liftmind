"""필수 불변조건 검증. 위반 시 InvariantError -> 해당 실행 무효.

리틀의 법칙과 정책 성능 순서는 여기서 검사하지 않는다 (진단·보고 전용).
"""
from __future__ import annotations

EPS = 1e-9


class InvariantError(AssertionError):
    pass


def _fail(sim, msg):
    raise InvariantError(f"t={sim.now:.3f}: {msg}")


def check_state(sim) -> None:
    from .sim import CLOSING, DONE, DWELL, IDLE, MOVING, ONBOARD, OPENING, WAITING
    from . import config as C

    if sim.now + EPS < sim.last_t:
        _fail(sim, f"time went backwards {sim.last_t} -> {sim.now}")

    seen = {}
    for (f, d), q in sim.waiting.items():
        for pid in q:
            p = sim.pax[pid]
            if pid in seen:
                _fail(sim, f"pid {pid} duplicated")
            seen[pid] = "wait"
            if p.state != WAITING or p.origin != f or p.direction != d:
                _fail(sim, f"pid {pid} bad waiting record")
    n_onboard = 0
    for car in sim.cars:
        if not 1 <= car.floor <= C.FLOORS:
            _fail(sim, f"car {car.idx} floor {car.floor} out of range")
        if not 0 <= len(car.onboard) <= sim.capacity:
            _fail(sim, f"car {car.idx} load {len(car.onboard)} exceeds capacity")
        if car.phase == MOVING:
            if car.door != "CLOSED":
                _fail(sim, f"car {car.idx} moving with door {car.door}")
            if car.next_floor is None or abs(car.next_floor - car.floor) != 1 \
                    or not 1 <= car.next_floor <= C.FLOORS:
                _fail(sim, f"car {car.idx} bad next_floor {car.next_floor}")
        expected_door = {IDLE: "CLOSED", MOVING: "CLOSED", OPENING: "OPENING",
                         DWELL: "OPEN", CLOSING: "CLOSING"}[car.phase]
        if car.door != expected_door:
            _fail(sim, f"car {car.idx} phase {car.phase} with door {car.door}")
        if (car.phase == IDLE) != (car.pending == 0):
            _fail(sim, f"car {car.idx} phase {car.phase} pending={car.pending}")
        if car.xfer is not None and car.phase != DWELL:
            _fail(sim, f"car {car.idx} transfer outside dwell")
        for pid in car.onboard:
            p = sim.pax[pid]
            if pid in seen:
                _fail(sim, f"pid {pid} in two places")
            seen[pid] = car.idx
            if p.state != ONBOARD or p.car != car.idx:
                _fail(sim, f"pid {pid} bad onboard record")
            n_onboard += 1
    n_wait = sum(1 for v in seen.values() if v == "wait")
    if sim.n_arrived != n_wait + n_onboard + sim.n_done:
        _fail(sim, f"conservation: arrived {sim.n_arrived} != wait {n_wait} + onboard "
                   f"{n_onboard} + done {sim.n_done}")
    owned = set()
    for car in sim.cars:
        for key in car.assigned:
            hc = sim.hall_calls.get(key)
            if hc is None or hc["car"] != car.idx or key in owned:
                _fail(sim, f"assignment mismatch {key} car {car.idx}")
            owned.add(key)
    if owned != set(sim.hall_calls):
        _fail(sim, "hall call without owner")


def final_check(sim, res) -> None:
    from .sim import CREATED, DONE
    from . import config as C

    done = 0
    for p in sim.pax:
        if p.state == DONE:
            done += 1
            if not (p.t_arrive - EPS <= p.t_board_start <= p.t_board_done <= p.t_alight_done):
                _fail(sim, f"pid {p.pid} time order broken")
            if abs(p.t_board_done - p.t_board_start - C.BOARD_TIME) > 1e-6:
                _fail(sim, f"pid {p.pid} boarding duration")
        elif p.state == CREATED and p.t_arrive <= sim.now:
            _fail(sim, f"pid {p.pid} never arrived")
    if done != sim.n_done:
        _fail(sim, "done counter mismatch")
    if res.unfinished == 0 and done == len(sim.pax):
        if sim.hall_calls or any(c.onboard or c.car_calls for c in sim.cars):
            _fail(sim, "residual calls after all passengers delivered")
