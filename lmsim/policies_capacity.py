"""용량 고려 ETA 후보 (탐색용). 공식 기준선 `policies.ETA`와 별개이며 그 코드를 바꾸지 않는다.

기존 `policies.project()`는 운행 규칙(motion)에 항상 full=False를 넘겨, 실제로는 만차로 통과할 차도
예측에서는 정차한다고 계산한다. 이 모듈은 예측 경로를 따라 '추정 탑승 인원' L을 함께 갱신하고,
L >= 정원이면 같은 운행 규칙 함수에 full=True를 넘긴다. 만차 차량을 후보에서 제외하지 않는다.

입력은 Observation(CarObs)뿐이다. 관측할 수 없는 승하차 인원에는 아래 가정을 쓴다.
  A1 카 호출 층 정차마다 정확히 ALIGHT_PER_CAR_CALL_STOP(1)명 하차.
     (버튼이 눌려 있으면 최소 1명은 확실하다. 실제 하차가 더 많으면 만차가 실제보다 오래 이어진다고 본다.)
  A2 승강장 호출 정차마다 BOARD_PER_HALL_STOP(1)명 탑승. 기존 EST_XFER = 1과 같은 가정.
  A3 정차 처리 순서는 시뮬레이터와 같이 하차 먼저, 그다음 탑승. L은 항상 0~정원으로 자른다.
시작 단계 (진행 중 승하차는 한 번만 반영):
  OPENING + stopped_for_car_call -> 하차 1명 가정 (L - 1)
  OPENING (승강장 호출로 정차)    -> 탑승 1명 가정 (L + 1)
  DWELL + xfer_kind = "alight"    -> 진행 중 하차자는 아직 load에 포함 -> L - 1
  DWELL + xfer_kind = "board"     -> 진행 중 탑승자는 이미 load에 포함 -> 변화 없음
  IDLE / MOVING / CLOSING         -> L = load
  (경과 시간 계산은 policies.project()와 같다: OPENING/DWELL은 처리 1건 후 문 닫힘으로 근사.)
보호 규칙:
  L >= 정원인데 남은 카 호출이 없으면 이 차가 어디로 가서 자리가 나는지 알 수 없다 (motion 규칙상 정지).
  이 경우 그 예측의 나머지는 full=False(기존 ETA와 같은 계산)로 진행하고 guard에 원인을 남긴다.
    GUARD_OBSERVED: 예측 정차가 한 번도 없는 시작 상태에서 발생 (예: 탑승 진행 중이라 목적층 버튼이 아직 없음).
    GUARD_PROJECTED: 예측 정차 뒤 발생 (A2로 가정한 탑승자의 목적층을 모르기 때문, 가정에서 생긴 경우).
"""
from __future__ import annotations

from dataclasses import dataclass

from . import config as C
from . import motion as M
from .policies import EST_XFER

ALIGHT_PER_CAR_CALL_STOP = 1   # A1
BOARD_PER_HALL_STOP = 1        # A2
GUARD_OBSERVED = "observed_start"
GUARD_PROJECTED = "projected"


@dataclass
class ProjInfo:
    """한 번의 경로 예측에 대한 진단 정보 (결정에는 쓰지 않음)."""
    start_load: int
    full_seen: bool = False      # 예측 중 만차 판단(full=True)이 한 번이라도 쓰였는지
    bypass: int = 0              # 만차 때문에 정차/문열림을 건너뛴 횟수
    guard: str | None = None     # 보호 규칙 적용 원인
    stops: int = 0               # 예측 경로의 정차 수
    min_load: int = 0
    max_load: int = 0


def _clamp(x: int, cap: int) -> int:
    return max(0, min(cap, x))


def start_load(car) -> int:
    """시작 단계의 진행 중 승하차를 한 번만 반영한 추정 인원."""
    L = car.load
    if car.phase == "OPENING":
        L = L - ALIGHT_PER_CAR_CALL_STOP if car.stopped_for_car_call else L + BOARD_PER_HALL_STOP
    elif car.phase == "DWELL" and car.xfer_kind == "alight":
        L -= ALIGHT_PER_CAR_CALL_STOP
    return _clamp(L, car.capacity)


def project_capacity(car, now, assigned, max_steps=2000):
    """policies.project()와 같은 경로 전개에 추정 인원 L과 만차 판단을 더한다.

    반환: (eta, info). eta = {(층, 방향): 예상 문열림 완료 시각}. 예측 중 만차가 한 번도 판단되지 않으면
    eta는 policies.project()와 같다.
    """
    cc, hc = set(car.car_calls), set(assigned)
    floor, d = car.floor, car.direction
    cap = car.capacity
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
    L = start_load(car)
    info = ProjInfo(start_load=L, min_load=L, max_load=L)
    cap_on = True

    def is_full() -> bool:
        nonlocal cap_on
        if not cap_on or L < cap:
            return False
        if not cc:                                     # 보호 규칙
            info.guard = GUARD_OBSERVED if info.stops == 0 else GUARD_PROJECTED
            cap_on = False
            return False
        info.full_seen = True
        return True

    def serve(sd):
        nonlocal t, d, L
        n = 0
        if floor in cc:                                # A1, A3: 하차 먼저
            cc.discard(floor)
            n += 1
            L = _clamp(L - ALIGHT_PER_CAR_CALL_STOP, cap)
        if (floor, sd) in hc:                          # A2
            eta[(floor, sd)] = t + C.DOOR_OPEN
            hc.discard((floor, sd))
            n += 1
            L = _clamp(L + BOARD_PER_HALL_STOP, cap)
        t += C.DOOR_OPEN + EST_XFER * n + C.DOOR_CLOSE
        d = sd
        info.stops += 1
        info.min_load, info.max_load = min(info.min_load, L), max(info.max_load, L)

    for _ in range(max_steps):
        if not hc:
            break
        full = is_full()
        if at_rest:
            act = M.decide_at_rest(floor, d, cc, hc, full)
            if full and act[0] != "open" and M.decide_at_rest(floor, d, cc, hc, False)[0] == "open":
                info.bypass += 1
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
            stop = M.should_stop(floor, d, cc, hc, full)
            if full and not stop and M.should_stop(floor, d, cc, hc, False):
                info.bypass += 1
            if stop:
                serve(M.serve_dir_on_stop(floor, d, cc, hc, full))
                at_rest = True
            elif M.has_ahead(floor, d, M.targets(cc, hc, full)):
                t += C.SEG_TIME
                floor += d
            else:
                at_rest = True
    return eta, info


class CapacityETA:
    """비용 = 새 호출 ETA + w * (기존 배정 호출들의 ETA 증가분 합). 경로 예측만 project_capacity()로 바꾼 후보.

    w와 동점 처리는 policies.ETA와 같다. last에는 마지막 결정의 차별 진단 정보를 남긴다.
    """

    def __init__(self, w: float = 1.0):
        self.w = w
        self.name = f"eta_cap_w{w:g}"
        self.last = None

    def reset(self):
        self.last = None

    def cost_info(self, car, obs):
        new = obs.new_call
        base, ib = project_capacity(car, obs.time, car.assigned)
        withn, iw = project_capacity(car, obs.time, car.assigned | {new})
        if new not in withn:
            return float("inf"), ib, iw
        delta = sum(withn[k] - base[k] for k in car.assigned if k in base and k in withn)
        return (withn[new] - obs.time) + self.w * delta, ib, iw

    def cost(self, car, obs):
        return self.cost_info(car, obs)[0]

    def assign(self, obs):
        f = obs.new_call[0]
        rows = [(c, *self.cost_info(c, obs)) for c in obs.cars]
        self.last = [{"cost": cost, "base": ib, "with_new": iw} for _, cost, ib, iw in rows]
        return min(rows, key=lambda r: (r[1], abs(r[0].floor - f), r[0].idx))[0].idx
