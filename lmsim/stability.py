"""안정성 판정 규칙 v2 (2026-11-09 사전 등록, 측정 전에 고정).

대기열 Q(t) = 도착했지만 아직 탑승을 시작하지 않은 승객 수.
측정 구간 [5, 35)분을 5분 구간 6개로 나눠 구간별 시간평균 Q1..Q6을 구한다.

시드 단위 판정 (세 조건 모두 만족하면 통과):
  R1 추세: Q1..Q6을 구간 중심 시각(분)에 최소제곱 직선 회귀한 기울기 b(명/분).
           30분 측정 구간 동안의 증가량 G = b x 25 (첫 구간과 마지막 구간 중심 간격).
           정규화 증가량 g = G / max(G_ABS, G_REL x Qbar). g <= 1 이면 통과.
           (Qbar = Q1..Q6 평균. 대기열이 0에 가까울 때는 절대 하한 G_ABS가 기준.)
  R2 종료 상태: 도착 종료 시각(35분)의 순간 대기 인원 <= END_Q_MAX, 그리고
           Q6 <= max(END_ABS, END_REL x median(Q1, Q2, Q3)).
  R3 배수: 측정 구간 승객 미하차 0명, 그리고 배수 시간
           (측정 구간 승객의 마지막 하차 - 35분) <= DRAIN_MAX_S.

도착률 단위 판정 (보정 시드 10개):
  안정 = 통과 시드 >= MIN_PASS (10개 중 9개) 그리고 시드별 g의 중앙값 <= MEDIAN_G_MAX.
  (한 시드의 우연한 변동은 허용하되, 시드 전반의 체계적 증가 추세는 불허.)
"""
from __future__ import annotations

import statistics

from . import config as C
from .sim import DONE

BIN_S = 300.0
N_BINS = 6
G_ABS = 2.0          # 명
G_REL = 0.5
END_Q_MAX = 16       # 명 (만차 2대 분량)
END_ABS = 4.0        # 명
END_REL = 2.0
DRAIN_MAX_S = 300.0
N_SEEDS = 10
MIN_PASS = 9
MEDIAN_G_MAX = 0.5

RULE_VERSION = "stability_v2"


def queue_profile(sim) -> dict:
    lo = sim.warmup_s
    end_arr = sim.warmup_s + sim.measure_s
    bins = [0.0] * N_BINS
    q_end = 0
    for p in sim.pax:
        if p.t_arrive > sim.now:
            continue
        stop = p.t_board_start if p.t_board_start is not None else sim.now
        for i in range(N_BINS):
            a, b = lo + i * BIN_S, lo + (i + 1) * BIN_S
            ov = min(stop, b) - max(p.t_arrive, a)
            if ov > 0:
                bins[i] += ov
        if p.t_arrive <= end_arr and (p.t_board_start is None or p.t_board_start > end_arr):
            q_end += 1
    q = [v / BIN_S for v in bins]
    xs = [(i + 0.5) * BIN_S / 60.0 for i in range(N_BINS)]
    mx, my = sum(xs) / N_BINS, sum(q) / N_BINS
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, q)) / sum((x - mx) ** 2 for x in xs)
    meas = [p for p in sim.pax if sim.warmup_s <= p.t_arrive < end_arr]
    if meas and all(p.state == DONE for p in meas):
        drain = max(0.0, max(p.t_alight_done for p in meas) - end_arr)
    else:
        drain = float("inf")
    return {"Q": q, "Qbar": my, "slope_per_min": slope, "G": slope * (xs[-1] - xs[0]),
            "q_end": q_end, "drain_s": drain}


def seed_verdict(sim, res) -> dict:
    prof = queue_profile(sim)
    g = prof["G"] / max(G_ABS, G_REL * prof["Qbar"])
    r1 = g <= 1.0
    r2 = prof["q_end"] <= END_Q_MAX and \
        prof["Q"][-1] <= max(END_ABS, END_REL * statistics.median(prof["Q"][:3]))
    r3 = res.unfinished == 0 and prof["drain_s"] <= DRAIN_MAX_S
    return {**prof, "g": g, "R1": r1, "R2": r2, "R3": r3, "pass": r1 and r2 and r3,
            "unfinished": res.unfinished, "mean_wait": res.metrics["mean_wait"],
            "p95_wait": res.metrics["p95_wait"]}


def rate_verdict(seed_vs: list) -> dict:
    if len(seed_vs) != N_SEEDS:
        raise ValueError(f"need exactly {N_SEEDS} seeds")
    n_pass = sum(v["pass"] for v in seed_vs)
    med_g = statistics.median(v["g"] for v in seed_vs)
    return {"stable": n_pass >= MIN_PASS and med_g <= MEDIAN_G_MAX, "n_pass": n_pass,
            "median_g": med_g,
            "mean_wait": statistics.fmean(v["mean_wait"] for v in seed_vs),
            "p95_wait": statistics.fmean(v["p95_wait"] for v in seed_vs),
            "mean_G": statistics.fmean(v["G"] for v in seed_vs),
            "mean_Q": [statistics.fmean(v["Q"][i] for v in seed_vs) for i in range(N_BINS)],
            "max_q_end": max(v["q_end"] for v in seed_vs),
            "unfinished": sum(v["unfinished"] for v in seed_vs),
            "max_drain_s": max(v["drain_s"] for v in seed_vs),
            "fails": {k: sum(not v[k] for v in seed_vs) for k in ("R1", "R2", "R3")}}


RULES = {k: v for k, v in dict(globals()).items()
         if k in ("BIN_S", "N_BINS", "G_ABS", "G_REL", "END_Q_MAX", "END_ABS", "END_REL",
                  "DRAIN_MAX_S", "N_SEEDS", "MIN_PASS", "MEDIAN_G_MAX", "RULE_VERSION")}
