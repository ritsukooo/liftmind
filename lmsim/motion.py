"""집합 선택 운행 규칙. 시뮬레이터와 ETA 경로 예측이 같은 함수를 공유한다.

car_calls: 카 호출 층 집합. assigned: 이 차에 배정된 층 호출 {(층, 방향)}.
full: 만차면 층 호출을 무시하고 카 호출만 처리 (재호출 무한 반복 방지).
"""
from __future__ import annotations

UP, DOWN = 1, -1


def targets(car_calls, assigned, full: bool) -> set:
    tg = set(car_calls)
    if not full:
        tg.update(f for f, _ in assigned)
    return tg


def has_ahead(floor: int, d: int, tg) -> bool:
    return any((f - floor) * d > 0 for f in tg)


def should_stop(floor, d, car_calls, assigned, full) -> bool:
    """운행 중 floor에 도달했을 때 정차 여부."""
    if floor in car_calls:
        return True
    if full:
        return False
    if (floor, d) in assigned:
        return True
    if (floor, -d) in assigned and not has_ahead(floor, d, targets(car_calls, assigned, full)):
        return True
    return False


def serve_dir_on_stop(floor, d, car_calls, assigned, full) -> int:
    if full or (floor, d) in assigned:
        return d
    if has_ahead(floor, d, targets(car_calls, assigned, full)):
        return d
    if (floor, -d) in assigned:
        return -d
    return d


def decide_at_rest(floor, direction, car_calls, assigned, full):
    """문이 닫힌 정지 상태에서 다음 행동: ("idle",) | ("open", 방향) | ("move", 방향)."""
    tg = targets(car_calls, assigned, full)
    if not tg:
        return ("idle",)
    if direction == 0:
        if not full:
            for d in (UP, DOWN):
                if (floor, d) in assigned:
                    return ("open", d)
        others = [f for f in tg if f != floor]
        if not others:
            return ("idle",)
        f = min(others, key=lambda x: (abs(x - floor), x))
        return ("move", UP if f > floor else DOWN)
    d = direction
    if not full and (floor, d) in assigned:
        return ("open", d)
    if floor in car_calls:
        return ("open", d)
    if has_ahead(floor, d, tg):
        return ("move", d)
    if not full and (floor, -d) in assigned:
        return ("open", -d)
    if has_ahead(floor, -d, tg):
        return ("move", -d)
    return ("idle",)
