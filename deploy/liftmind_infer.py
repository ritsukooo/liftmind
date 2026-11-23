"""LiftMind 학생 MLP 최소 추론 코드 (Raspberry Pi 4B: Python 3.7.3 + NumPy 1.16.2 대상).

- 모델 형식: .npz (숫자 배열 + 고정 길이 문자열만, pickle 없음). 반드시 allow_pickle=False로 읽는다.
- 구조: 입력 95 -> 32 -> 16 -> 1, 은닉층 ReLU, 출력 시그모이드 = P(차 A 선택).
- 정규화: x_norm = (x - mu) / sd (학습 데이터 기준, 모델 파일에 포함).
- 출력 처리: P(A) >= threshold(0.5) 이면 차 A(인덱스 0), 아니면 차 B(1).
사용하는 NumPy API: load, asarray, array, dot, maximum, exp, clip (모두 1.16에 있음).
"""
import numpy as np

FORMAT_VERSION = "liftmind-mlp-npz-1"


class NpzMLP(object):
    def __init__(self, path):
        with np.load(path, allow_pickle=False) as z:
            ver = str(z["format_version"])
            if ver != FORMAT_VERSION:
                raise ValueError("unsupported model format: %s" % ver)
            n = int(z["n_layers"])
            self.W = [np.array(z["W%d" % i], dtype=np.float64) for i in range(n)]
            self.b = [np.array(z["b%d" % i], dtype=np.float64) for i in range(n)]
            self.mu = np.array(z["mu"], dtype=np.float64)
            self.sd = np.array(z["sd"], dtype=np.float64)
            self.feature_dim = int(z["feature_dim"])
            self.threshold = float(z["threshold"])
            self.model_id = str(z["model_id"])
        if self.mu.shape != (self.feature_dim,) or self.W[0].shape[0] != self.feature_dim:
            raise ValueError("shape mismatch in model file")

    def proba(self, X):
        X = np.asarray(X, dtype=np.float64)
        if X.ndim == 1:
            X = X.reshape(1, -1)
        if X.shape[1] != self.feature_dim:
            raise ValueError("expected %d features, got %d" % (self.feature_dim, X.shape[1]))
        h = (X - self.mu) / self.sd
        last = len(self.W) - 1
        for i in range(len(self.W)):
            z = h.dot(self.W[i]) + self.b[i]
            h = np.maximum(z, 0.0) if i < last else z
        z = h[:, 0]
        return 1.0 / (1.0 + np.exp(-np.clip(z, -30.0, 30.0)))

    def choose(self, x):
        return 0 if float(self.proba(x)[0]) >= self.threshold else 1


class PiStudentPolicy(object):
    """시뮬레이터 정책 인터페이스: 관측 -> 특징(lmsim.student_features) -> NpzMLP -> 차 인덱스."""
    name = "student_mlp_npz"

    def __init__(self, model, record=False):
        from lmsim.student_features import features
        self.model, self._features, self.record, self.probs = model, features, record, []

    def reset(self):
        self.probs = []

    def assign(self, obs):
        p = float(self.model.proba(self._features(obs))[0])
        if self.record:
            self.probs.append(p)
        return 0 if p >= self.model.threshold else 1
