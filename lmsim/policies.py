"""기준 배차 정책: 교대 배정, 최근접, ETA. 모두 Observation만 사용."""
from __future__ import annotations

from . import config as C
from . import motion as M

EST_XFER = 1.0   # 정차 시 승하차 1명 가정 (실제 인원은 관측 불가)


class RoundRobin:
    name = "round_robin"

    def reset(self):
        self._next = 0

    def assign(self, obs):
        k = self._next % len(obs.cars)
        self._next += 1
        return k


class Nearest:
    name = "nearest"

    def reset(self):
        pass

    def assign(self, obs):
        f = obs.new_call[0]
        return min(obs.cars, key=lambda c: (abs(c.floor - f), c.phase != "IDLE", c.idx)).idx


def project(car, now, assigned, max_steps=2000) -> dict:
    """car의 확정 경로를 운행 규칙대로 펼쳐 각 배정 층 호출의 예상 문열림 완료 시각을 반환.

    만차 여부, 미래 승객의 카 호출은 고려하지 않는다 (관측 불가 / 근사).
    """
    cc, hc = set(car.car_calls), set(assigned)
    floor, d = car.floor, car.direction
    eta = {}
    if car.phase == "IDLE":
        t, at_rest = now, True
    elif car.phase == "MOVING":
        t, floor, at_rest = car.t_action_end, car.next_floor, False
    elif car.phase == "OPENING":
        t, d, at_rest = car.t_action_end + EST_XFER + C.DOOR_CLOSE, car.serve_dir, True
    elif car.phase == "DWELL":
        t, d, at_rest = car.t_action_end + C.DOOR_CLOSE, car.serve_dir, True
    else:  # CLOSING
        t, at_rest = car.t_action_end, True

    def serve(sd):
        nonlocal t, d
        n = 0
        if (floor, sd) in hc:
            eta[(floor, sd)] = t + C.DOOR_OPEN
            hc.discard((floor, sd))
            n += 1
        if floor in cc:
            cc.discard(floor)
            n += 1
        t += C.DOOR_OPEN + EST_XFER * n + C.DOOR_CLOSE
        d = sd

    for _ in range(max_steps):
        if not hc:
            break
        if at_rest:
            act = M.decide_at_rest(floor, d, cc, hc, False)
            if act[0] == "idle":
                break
            if act[0] == "open":
                serve(act[1])
            else:
                d = act[1]
                t += C.START_OVERHEAD + C.SEG_TIME
                floor += d
                at_rest = False
        else:
            if M.should_stop(floor, d, cc, hc, False):
                serve(M.serve_dir_on_stop(floor, d, cc, hc, False))
                at_rest = True
            elif M.has_ahead(floor, d, M.targets(cc, hc, False)):
                t += C.SEG_TIME
                floor += d
            else:
                at_rest = True
    return eta


class ETA:
    """비용 = 새 호출 ETA + w * (기존 배정 호출들의 ETA 증가분 합)."""

    def __init__(self, w: float = 1.0):
        self.w = w
        self.name = f"eta_w{w:g}"

    def reset(self):
        pass

    def cost(self, car, obs):
        new = obs.new_call
        base = project(car, obs.time, car.assigned)
        withn = project(car, obs.time, car.assigned | {new})
        if new not in withn:
            return float("inf")
        delta = sum(withn[k] - base[k] for k in car.assigned if k in base and k in withn)
        return (withn[new] - obs.time) + self.w * delta

    def assign(self, obs):
        f = obs.new_call[0]
        return min(obs.cars, key=lambda c: (self.cost(c, obs), abs(c.floor - f), c.idx)).idx
