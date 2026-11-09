"""승객 도착 시나리오 생성. 정책과 무관하게 먼저 만들어 모든 정책에 동일하게 제공."""
from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass

from . import config as C


@dataclass(frozen=True)
class PassengerSpec:
    pid: int
    t: float
    origin: int
    dest: int


@dataclass(frozen=True)
class Scenario:
    pattern: str
    rate_per_min: float
    seed: int | None
    split: str
    passengers: tuple

    def digest(self) -> str:
        h = hashlib.sha256()
        for p in self.passengers:
            h.update(f"{p.pid},{p.t!r},{p.origin},{p.dest};".encode())
        return h.hexdigest()[:16]


def derive_rng(*parts) -> random.Random:
    key = "|".join(str(p) for p in parts).encode()
    return random.Random(int.from_bytes(hashlib.sha256(key).digest()[:8], "big"))


def _draw_od(rng: random.Random, pattern: str) -> tuple[int, int]:
    from_lobby, to_lobby, _ = C.OD_SHARES[pattern]
    u = rng.random()
    upper = 2 + int(rng.random() * (C.FLOORS - 1))          # 2..FLOORS
    if u < from_lobby:
        return 1, upper
    if u < from_lobby + to_lobby:
        return upper, 1
    o = 2 + int(rng.random() * (C.FLOORS - 1))
    d = 2 + int(rng.random() * (C.FLOORS - 2))               # 2..FLOORS-1
    if d >= o:
        d += 1
    return o, d


def generate(pattern: str, rate_per_min: float, seed: int, split: str,
             duration_s: float = C.ARRIVAL_END_S, allow_sealed: bool = False) -> Scenario:
    if pattern not in C.OD_SHARES:
        raise ValueError(pattern)
    C.check_seed(seed, split, allow_sealed=allow_sealed)
    rng = derive_rng("scenario", pattern, f"{rate_per_min:.6f}", seed)
    lam = rate_per_min / 60.0
    t, out = 0.0, []
    while True:
        t += -math.log(1.0 - rng.random()) / lam
        if t >= duration_s:
            break
        o, d = _draw_od(rng, pattern)
        out.append(PassengerSpec(len(out), t, o, d))
    return Scenario(pattern, rate_per_min, seed, split, tuple(out))


def from_list(items, pattern: str = "general") -> Scenario:
    """손계산 테스트용: [(t, origin, dest), ...]."""
    ps = tuple(PassengerSpec(i, float(t), o, d) for i, (t, o, d) in enumerate(items))
    return Scenario(pattern, 0.0, None, "manual", ps)
