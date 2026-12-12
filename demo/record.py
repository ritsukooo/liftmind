"""난이도별 최고 기록 (AI보다 몇 초 빨랐는지). 파일이 없거나 깨져도 게임은 계속된다."""
from __future__ import annotations

import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "best.json"


def load(path=PATH):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return {str(k): float(v) for k, v in data.items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def update(level, lead_s, path=PATH):
    """lead_s = AI 평균 대기 - 내 평균 대기. 신기록이면 저장하고 True."""
    best = load(path)
    if level in best and lead_s <= best[level]:
        return False
    best[level] = round(lead_s, 2)
    try:
        Path(path).write_text(json.dumps(best), encoding="utf-8")
    except OSError:
        pass
    return True
