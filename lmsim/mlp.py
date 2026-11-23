"""작은 MLP (입력 -> 32 -> 16 -> 1, ReLU, 시그모이드). NumPy 1.16에도 있는 기본 API만 사용.

출력 = P(차 A 선택). 가중치·정규화 값은 JSON으로 저장해 Raspberry Pi로 옮길 수 있게 한다.
"""
from __future__ import annotations

import json
import ntpath
import os

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_DIR = os.path.join(REPO_ROOT, "results")


def resolve_result_path(p: str) -> str:
    """결과 파일에 기록된 모델 경로를 '이 저장소의 results/' 기준 경로로 해석한다.

    허용 형식:
      - 저장소 상대 경로: "results/mlp_v2/student_b.json" (구분자 / 또는 \\)
      - 과거 기록의 절대 경로 (Windows "C:\\...\\results\\..." 또는 POSIX "/.../results/..."):
        마지막 "results" 구간 이후만 취해 이 저장소의 results/에 붙인다 (기록 파일은 수정하지 않음).
    차단: "..", ".", 빈 구간, results 외 상대 경로, 해석 결과가 results/ 밖인 경우 -> ValueError.
    """
    if not isinstance(p, str) or not p:
        raise ValueError("empty model path")
    parts = p.replace("\\", "/").split("/")
    is_abs = os.path.isabs(p) or ntpath.isabs(p) or bool(ntpath.splitdrive(p)[0])
    if is_abs:
        if "results" not in parts:
            raise ValueError("absolute path without results/: %r" % p)
        idx = len(parts) - 1 - parts[::-1].index("results")
    else:
        if parts[0] != "results":
            raise ValueError("relative path must start with results/: %r" % p)
        idx = 0
    tail = parts[idx + 1:]
    if not tail or any(s in ("", ".", "..") for s in tail):
        raise ValueError("unsafe path segments: %r" % p)
    cand = os.path.realpath(os.path.join(RESULTS_DIR, *tail))
    base = os.path.realpath(RESULTS_DIR)
    if os.path.commonpath([cand, base]) != base or cand == base:
        raise ValueError("path escapes results/: %r" % p)
    return cand


def to_result_relpath(path: str) -> str:
    """기록용: 저장소 기준 상대 경로 (구분자 /)."""
    rel = os.path.relpath(resolve_result_path(path), REPO_ROOT)
    return rel.replace("\\", "/")


class MLP:
    def __init__(self, sizes=(95, 32, 16, 1), seed=0):
        rs = np.random.RandomState(seed)
        self.sizes = tuple(sizes)
        self.W = [rs.randn(a, b) * np.sqrt(2.0 / a) for a, b in zip(sizes[:-1], sizes[1:])]
        self.b = [np.zeros(b) for b in sizes[1:]]
        self.mu = np.zeros(sizes[0])
        self.sd = np.ones(sizes[0])

    def _forward(self, X):
        acts = [X]
        h = X
        for i, (W, b) in enumerate(zip(self.W, self.b)):
            z = h.dot(W) + b
            h = np.maximum(z, 0.0) if i < len(self.W) - 1 else z
            acts.append(h)
        return acts

    def proba(self, X):
        X = (np.asarray(X, dtype=float) - self.mu) / self.sd
        z = self._forward(X)[-1][..., 0]
        return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))

    def fit(self, X, t, w=None, epochs=30, lr=1e-3, batch=256, l2=1e-4, seed=0, X_val=None, t_val=None):
        X = np.asarray(X, dtype=float)
        t = np.asarray(t, dtype=float)
        w = np.ones(len(X)) if w is None else np.asarray(w, dtype=float)
        self.mu = X.mean(axis=0)
        self.sd = np.maximum(X.std(axis=0), 1e-6)
        Xn = (X - self.mu) / self.sd
        rs = np.random.RandomState(seed)
        params = self.W + self.b
        m = [np.zeros_like(p) for p in params]
        v = [np.zeros_like(p) for p in params]
        b1, b2, eps, step = 0.9, 0.999, 1e-8, 0
        hist = []
        for ep in range(epochs):
            idx = rs.permutation(len(Xn))
            for s in range(0, len(idx), batch):
                j = idx[s:s + batch]
                acts = self._forward(Xn[j])
                p = 1.0 / (1.0 + np.exp(-np.clip(acts[-1][:, 0], -30, 30)))
                g = ((p - t[j]) * w[j] / w[j].sum())[:, None]          # 가중 BCE의 로짓 기울기
                gW, gb = [None] * len(self.W), [None] * len(self.b)
                for i in range(len(self.W) - 1, -1, -1):
                    gW[i] = acts[i].T.dot(g) + l2 * self.W[i]
                    gb[i] = g.sum(axis=0)
                    if i > 0:
                        g = g.dot(self.W[i].T) * (acts[i] > 0)
                grads = gW + gb
                step += 1
                for k, (pp, gg) in enumerate(zip(params, grads)):
                    m[k] = b1 * m[k] + (1 - b1) * gg
                    v[k] = b2 * v[k] + (1 - b2) * gg * gg
                    mh = m[k] / (1 - b1 ** step)
                    vh = v[k] / (1 - b2 ** step)
                    pp -= lr * mh / (np.sqrt(vh) + eps)
            if X_val is not None:
                acc = float(((self.proba(X_val) >= 0.5) == (np.asarray(t_val) >= 0.5)).mean())
                hist.append(acc)
        return hist

    def to_json(self):
        return {"sizes": list(self.sizes), "W": [w.tolist() for w in self.W], "b": [b.tolist() for b in self.b],
                "mu": self.mu.tolist(), "sd": self.sd.tolist()}

    @classmethod
    def from_json(cls, d):
        m = cls(d["sizes"])
        m.W = [np.array(w) for w in d["W"]]
        m.b = [np.array(b) for b in d["b"]]
        m.mu, m.sd = np.array(d["mu"]), np.array(d["sd"])
        return m

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_json(), f)

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as f:
            return cls.from_json(json.load(f))


class StudentPolicy:
    """관측 특징 -> MLP -> 차 선택. P(A) >= 0.5 이면 A(0)."""
    name = "student_mlp"

    def __init__(self, model):
        from .student_features import features
        self.model, self._features = model, features

    def reset(self):
        pass

    def assign(self, obs):
        p = float(self.model.proba(np.array([self._features(obs)]))[0])
        return 0 if p >= 0.5 else 1
