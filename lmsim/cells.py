"""보정표(results/calibration.json) 로드와 평가 셀 정의. config.py의 상수는 건드리지 않는다."""
from __future__ import annotations

import json
import os

from . import config as C

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CALIB_PATH = os.path.join(ROOT, "results", "calibration_v2.json")


def load_calibration(path: str = CALIB_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        calib = json.load(f)
    if calib.get("status") != "adopted":
        raise RuntimeError(f"calibration {path} status={calib.get('status')!r}; not adopted")
    return calib


ETA_W_PATH = os.path.join(ROOT, "results", "eta_w_selection.json")


def load_eta_w(path: str = ETA_W_PATH) -> float:
    """검증 세트에서 고정된 ETA w (이후 단계는 이 값만 사용)."""
    with open(path, encoding="utf-8") as f:
        return float(json.load(f)["selected_w"])


def rate_for(pattern: str, rho: float, calib: dict) -> float:
    """rho -> 승객/분. 보정표에 고정된 값을 그대로 사용 (시나리오 난수가 이 값에 묶임)."""
    return calib["rate_per_min"][pattern][f"{rho:g}"]


def trained_cells():
    return [(p, r) for p in C.PATTERNS for r in C.RHO_TRAINED]


def unseen_cells():
    return [(p, r) for p in C.PATTERNS for r in C.RHO_UNSEEN]
