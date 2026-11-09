"""LiftMind 실험 상수, 시드 범위, 평가 규모 (사전 등록 값).

시간 단위는 초. 층 번호는 1(로비)~FLOORS.
"""
from __future__ import annotations

# ---------------------------------------------------------------- 건물
FLOORS = 10
N_CARS = 2
CAPACITY = 8

# ---------------------------------------------------------------- 시간 상수
# 이동시간 정의: 정지 상태에서 출발하는 1회 운행마다 START_OVERHEAD 1회 +
# 층간 구간(segment)마다 SEG_TIME. 1층 -> 5층 = 구간 4개 -> 0.5 + 4*1.5 = 6.5초.
SEG_TIME = 1.5
START_OVERHEAD = 0.5
DOOR_OPEN = 2.0
DOOR_CLOSE = 2.0
BOARD_TIME = 1.0
ALIGHT_TIME = 1.0


def travel_time(segments: int) -> float:
    """정지 -> 정지 1회 운행 시간 (중간 정차 없음)."""
    if segments <= 0:
        return 0.0
    return START_OVERHEAD + SEG_TIME * segments


# ---------------------------------------------------------------- 에피소드
WARMUP_S = 300.0      # 5분, 지표 제외
MEASURE_S = 1800.0    # 30분
DRAIN_CAP_S = 900.0   # 도착 종료 후 배수 상한 15분
ARRIVAL_END_S = WARMUP_S + MEASURE_S

# ---------------------------------------------------------------- 교통 패턴
# (로비에서 출발, 로비로 도착, 층간) 비율
PATTERNS = ("up_peak", "down_peak", "lunch", "general")
OD_SHARES = {
    "up_peak": (0.80, 0.10, 0.10),
    "down_peak": (0.10, 0.80, 0.10),
    "lunch": (0.45, 0.45, 0.10),
    "general": (1 / 3, 1 / 3, 1 / 3),
}

# ---------------------------------------------------------------- 교통량 (rho)
RHO_TRAINED = (0.4, 0.6, 0.8)   # 학습 교통량 3개
RHO_UNSEEN = (0.3, 0.95)        # 미학습 교통량 2개
# rho -> 승객/분 변환표는 보정 시드(calib)로 측정 후 고정. 아직 미측정.
CALIBRATION_PER_MIN: dict | None = None

# ---------------------------------------------------------------- 시드 범위 (포함 구간)
SEED_RANGES = {
    "train": (0, 999),
    "val": (10000, 10099),
    "mlp_val": (20000, 20049),      # 학생 MLP 검증 (2026-11-09 추가)
    "mlp_cmp": (30000, 30049),      # 학생 MLP 최종 비교, 1회만 (2026-11-09 추가)
    "dev": (60000, 60099),          # 개발·디버깅 전용 (이번 단계에서 추가)
    "calib": (70000, 70049),        # 수송능력 보정 전용
    "test_trained": (90000, 90049),  # 봉인
    "test_unseen": (95000, 95024),   # 봉인
}
SEALED_SPLITS = frozenset({"test_trained", "test_unseen"})


class SealedSeedError(RuntimeError):
    pass


def check_seed(seed: int, split: str, allow_sealed: bool = False) -> None:
    if split not in SEED_RANGES:
        raise ValueError(f"unknown split {split!r}")
    lo, hi = SEED_RANGES[split]
    if not lo <= seed <= hi:
        raise ValueError(f"seed {seed} outside {split} range {lo}-{hi}")
    if split in SEALED_SPLITS and not allow_sealed:
        raise SealedSeedError(f"split {split!r} is sealed; final test not allowed")


def _check_disjoint() -> None:
    items = sorted(SEED_RANGES.values())
    for (a_lo, a_hi), (b_lo, b_hi) in zip(items, items[1:]):
        assert a_hi < b_lo, "seed ranges overlap"


_check_disjoint()

# ---------------------------------------------------------------- 평가 규모
# 시나리오 = (패턴, rho, 시드). 같은 시드 번호를 여러 셀에서 쓰되
# 난수는 (패턴, rho, 시드)를 해시해 셀마다 독립으로 만든다.
CELLS_TRAINED = len(PATTERNS) * len(RHO_TRAINED)   # 12
CELLS_UNSEEN = len(PATTERNS) * len(RHO_UNSEEN)     # 8

VAL_SEEDS_PER_CELL = 25        # 검증: 학습 rho 12셀 x 25 = 300
PILOT_SEEDS_PER_CELL = 3       # 파일럿: 20셀 x 3 = 60 (검증 시드, 시간 측정 전용)
TEST_TIERS = {
    # 단계: (학습 셀당 시드, 미학습 셀당 시드, 측정 구간 초)
    "A": (50, 25, 1800.0),   # 600 + 200 = 800
    "B": (30, 15, 1800.0),   # 360 + 120 = 480
    "C": (30, 15, 1200.0),   # 360 + 120 = 480 (20분)
}
TEST_TIME_BUDGET_H = 5.0
TEST_SAFETY_FACTOR = 1.2


def evaluation_plan() -> dict:
    plan = {
        "validation": CELLS_TRAINED * VAL_SEEDS_PER_CELL,
        "pilot": (CELLS_TRAINED + CELLS_UNSEEN) * PILOT_SEEDS_PER_CELL,
    }
    for tier, (st, su, _) in TEST_TIERS.items():
        plan[f"test_{tier}"] = (CELLS_TRAINED * st, CELLS_UNSEEN * su)
    return plan
