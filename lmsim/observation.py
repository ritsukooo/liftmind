"""배차기가 받는 유일한 입력. 실제 미래 도착, 대기 승객의 목적지·인원, 탑승객 개인 목적지는 없다."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CarObs:
    idx: int
    floor: int              # 마지막으로 도달한 층
    direction: int          # +1 / -1 / 0
    phase: str              # IDLE MOVING OPENING DWELL CLOSING
    load: int               # 하중 센서 기준 인원
    capacity: int
    car_calls: frozenset    # 눌린 카 버튼
    assigned: frozenset     # 배정된 층 호출 {(층, 방향)}
    serve_dir: int          # 정차 중 서비스 방향
    next_floor: int | None  # 운행 중 다음 층
    t_action_end: float | None  # 현재 동작(이동 1구간, 문 개폐, 승하차 1명) 종료 시각
    xfer_kind: str | None = None        # 승하차 진행 중 종류 "alight"/"board" (하중 증감 방향)
    stopped_for_car_call: bool = False  # 현재 정차(문 열림~승하차)가 카 호출 때문인지 (제어기 기억)


@dataclass(frozen=True)
class Observation:
    time: float
    cars: tuple             # CarObs
    hall_calls: tuple       # ((층, 방향, 등록시각, 배정차 | -1=배정 중인 새 호출), ...)
    new_call: tuple         # (층, 방향)
    pattern: str            # 공개된 운영 시간표 정보
    boardings_recent: int = 0      # 최근 recent_window_s초 동안 탑승 인원 (하중 센서)
    recent_window_s: float = 0.0
