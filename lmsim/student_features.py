"""학생 MLP 입력 특징: Observation만 사용 (Python 3.7 호환 문법, 외부 패키지 없음).

블록 구조 (A/B 교환 증강을 위해 고정):
  [새 호출 2] [차 A 42] [차 B 42] [대기 3] [전역 6] = 95
차 블록 (42):
  위치(정규화) 1, 호출층 대비 상대위치 1, 방향 one-hot(상/하/정지) 3, 문 단계 one-hot(닫힘/여닫는 중/열림) 3,
  탑승 인원/정원 1, 카 호출 비트맵 10, 배정 상행 호출 비트맵 10, 배정 하행 호출 비트맵 10,
  새 호출까지 ETA/60 1, ETA 비용 증가분/60 1, 남은 정차 수/10 1
대기 (3): 미처리 호출 최대 경과/60, 평균 경과/60, 미처리 호출 수/10
전역 (6): 패턴 one-hot 4, 추정 도착률(명/분)/20, 경과 시각/2100
"""
from __future__ import annotations

from . import config as C
from .policies import ETA, project

CAR_DIM = 42
CALL_DIM, WAIT_DIM, GLOBAL_DIM = 2, 3, 6
FEATURE_DIM = CALL_DIM + 2 * CAR_DIM + WAIT_DIM + GLOBAL_DIM
_ETA = ETA(1.0)
_DOOR = {"IDLE": 0, "MOVING": 0, "OPENING": 1, "CLOSING": 1, "DWELL": 2}


def _rate_per_min(obs):
    return (obs.boardings_recent + len(obs.hall_calls)) / max(obs.recent_window_s, 60.0) * 60.0


def _car_block(c, obs):
    f, d = obs.new_call
    F = C.FLOORS
    v = [(c.floor - 1) / (F - 1), (c.floor - f) / (F - 1)]
    v += [1.0 if c.direction == 1 else 0.0, 1.0 if c.direction == -1 else 0.0, 1.0 if c.direction == 0 else 0.0]
    door = [0.0, 0.0, 0.0]
    door[_DOOR[c.phase]] = 1.0
    v += door
    v.append(c.load / c.capacity)
    v += [1.0 if k in c.car_calls else 0.0 for k in range(1, F + 1)]
    v += [1.0 if (k, 1) in c.assigned else 0.0 for k in range(1, F + 1)]
    v += [1.0 if (k, -1) in c.assigned else 0.0 for k in range(1, F + 1)]
    withn = project(c, obs.time, c.assigned | {obs.new_call})
    eta_new = (withn[obs.new_call] - obs.time) if obs.new_call in withn else 600.0
    v += [eta_new / 60.0, min(_ETA.cost(c, obs), 600.0) / 60.0,
          (len(c.car_calls) + len(c.assigned)) / 10.0]
    return v


def features(obs) -> list:
    f, d = obs.new_call
    x = [(f - 1) / (C.FLOORS - 1), float(d)]
    for c in obs.cars:
        x += _car_block(c, obs)
    ages = [obs.time - t for (_, _, t, car) in obs.hall_calls if car != -1]
    x += [max(ages) / 60.0 if ages else 0.0, (sum(ages) / len(ages)) / 60.0 if ages else 0.0,
          len(obs.hall_calls) / 10.0]
    x += [1.0 if obs.pattern == p else 0.0 for p in C.PATTERNS]
    x += [_rate_per_min(obs) / 20.0, obs.time / C.ARRIVAL_END_S]
    return x


def swap_ab(x: list) -> list:
    a0 = CALL_DIM
    b0 = a0 + CAR_DIM
    return x[:a0] + x[b0:b0 + CAR_DIM] + x[a0:b0] + x[b0 + CAR_DIM:]
