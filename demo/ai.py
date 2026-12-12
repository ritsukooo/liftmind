"""대결 상대: 학생 MLP v2. 선택과 함께 A를 고를 확률을 알려준다."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from lmsim.mlp import MLP, resolve_result_path
from lmsim.student_features import features

SELECTION = Path(__file__).resolve().parents[1] / "results" / "mlp_v2" / "selection.json"


class AiPlayer:
    name = "student_mlp"

    def __init__(self, model):
        self.model = model

    def prob_a(self, obs):
        return float(self.model.proba(np.array([features(obs)]))[0])

    def assign(self, obs):
        return 0 if self.prob_a(obs) >= 0.5 else 1


def load_ai():
    with SELECTION.open(encoding="utf-8") as f:
        selection = json.load(f)
    return AiPlayer(MLP.load(resolve_result_path(selection["variants"][selection["selected"]]["path"])))
