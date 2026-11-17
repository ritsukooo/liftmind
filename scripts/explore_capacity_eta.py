"""용량 고려 ETA 1단계 탐색 평가 (사전 기록: docs/experiment_log.md '2026-11-17 용량 고려 ETA 1단계 탐색 평가').

  .venv\\Scripts\\python.exe scripts/explore_capacity_eta.py

ETA(w=1.0) vs CapacityETA(w=1.0), 개발 시드 60000-60009 x 학습 12셀, 같은 시나리오.
탐색 평가이며 판정하지 않는다. 결과 파일이 이미 있으면 중단한다.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lmsim import config as C                                              # noqa: E402
from lmsim.cells import load_calibration, load_eta_w, rate_for, trained_cells  # noqa: E402
from lmsim.policies import ETA                                             # noqa: E402
from lmsim.policies_capacity import GUARD_OBSERVED, GUARD_PROJECTED, CapacityETA  # noqa: E402
from lmsim.scenario import generate                                        # noqa: E402
from lmsim.sim import Simulator                                            # noqa: E402

SEEDS = range(60000, 60010)
SPLIT = "dev"
N_BOOT, BOOT_SEED = 10_000, 20261117
OUT = os.path.join(ROOT, "results", "capacity_eta", "explore_dev.json")
POLICY_FILE = os.path.join(ROOT, "lmsim", "policies_capacity.py")
EXPECTED_SHA = "6b96163f6260c86e3fb4915f7ef7287e342cae51b878f9cc801312965712fae8"


class Runner:
    """운행 정책의 결정을 그대로 반환. 같은 관측에서 상대 정책 선택도 계산 (시간 측정 제외)."""

    def __init__(self, acting, shadow):
        self.acting, self.shadow = acting, shadow
        self.name = acting.name

    def reset(self):
        self.acting.reset()
        self.shadow.reset()
        self.n = self.disagree = 0
        self.times = []
        self.n_proj = self.n_full_proj = 0
        self.guard = {GUARD_OBSERVED: 0, GUARD_PROJECTED: 0}
        self.dec_guard = {GUARD_OBSERVED: 0, GUARD_PROJECTED: 0}
        self.dec_full = 0
        self.bypass_proj = 0

    def assign(self, obs):
        t0 = time.perf_counter()
        k = self.acting.assign(obs)
        self.times.append(time.perf_counter() - t0)
        ks = self.shadow.assign(obs)
        self.n += 1
        self.disagree += (k != ks)
        cap = self.acting if isinstance(self.acting, CapacityETA) else None
        if cap is not None:                                 # 보호 규칙·만차 판단 집계 (운행 정책 = CapacityETA일 때만)
            seen = set()
            full_dec = False
            for row in cap.last:
                for info in (row["base"], row["with_new"]):
                    self.n_proj += 1
                    self.n_full_proj += info.full_seen
                    self.bypass_proj += info.bypass > 0
                    full_dec |= info.full_seen
                    if info.guard:
                        self.guard[info.guard] += 1
                        seen.add(info.guard)
            for g in seen:
                self.dec_guard[g] += 1
            self.dec_full += full_dec
        return k


def run_one(pat, rho, seed, calib, w):
    sc = generate(pat, rate_for(pat, rho, calib), seed, SPLIT)
    out = {}
    for name, acting, shadow in (("ETA", ETA(w), CapacityETA(w)), ("CAP", CapacityETA(w), ETA(w))):
        pol = Runner(acting, shadow)
        r = Simulator(sc, pol, check=True).run()
        out[name] = {"digest": r.scenario_digest, "mean_wait": r.metrics["mean_wait"], "p95": r.metrics["p95_wait"],
                     "gt60": r.metrics["frac_wait_gt60"], "ride": r.metrics["mean_ride"], "unfinished": r.unfinished,
                     "n_measured": r.n_measured, "n_dec": pol.n, "disagree_with_other": pol.disagree,
                     "times_s": pol.times}
        if name == "CAP":
            out[name].update(n_proj=pol.n_proj, n_full_proj=pol.n_full_proj, bypass_proj=pol.bypass_proj,
                             guard_proj=dict(pol.guard), guard_dec=dict(pol.dec_guard), dec_full=pol.dec_full)
    assert out["ETA"]["digest"] == out["CAP"]["digest"]
    return out


def boot(ep, cells, rng):
    """셀 층화 짝지은 부트스트랩: 셀 안에서 시드를 복원 추출, 두 정책 값을 같은 시드로."""
    imp, diff = [], []
    for _ in range(N_BOOT):
        se = sc = 0.0
        n = 0
        for c in cells:
            xs = ep[c]
            for _ in range(len(xs)):
                x = xs[rng.randrange(len(xs))]
                se += x["ETA"]["mean_wait"]
                sc += x["CAP"]["mean_wait"]
                n += 1
        imp.append(1 - sc / se)
        diff.append((sc - se) / n)
    imp.sort()
    diff.sort()
    lo, hi = int(0.025 * N_BOOT), int(0.975 * N_BOOT) - 1
    return [imp[lo], imp[hi]], [diff[lo], diff[hi]]


def summarize(ep, cells, rng):
    xs = [x for c in cells for x in ep[c]]
    s = {}
    for pol in ("ETA", "CAP"):
        s[pol] = {k: statistics.fmean(x[pol][k] for x in xs) for k in ("mean_wait", "p95", "gt60", "ride")}
        s[pol]["unfinished"] = sum(x[pol]["unfinished"] for x in xs)
    s["improvement"] = 1 - s["CAP"]["mean_wait"] / s["ETA"]["mean_wait"]
    s["mean_diff_s"] = s["CAP"]["mean_wait"] - s["ETA"]["mean_wait"]
    s["ci95_improvement"], s["ci95_diff_s"] = boot(ep, cells, rng)
    s["p95_change"] = s["CAP"]["p95"] / s["ETA"]["p95"] - 1
    s["ride_change"] = s["CAP"]["ride"] / s["ETA"]["ride"] - 1
    s["n_episodes"] = len(xs)
    return s


def main():
    if os.path.exists(OUT):
        sys.exit(f"{OUT} exists; not overwriting.")
    with open(POLICY_FILE, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    if sha != EXPECTED_SHA:
        sys.exit(f"policies_capacity.py changed (sha {sha}); not running.")
    calib, w = load_calibration(), load_eta_w()
    assert w == 1.0
    cells = [tuple(c) for c in trained_cells()]
    t0 = time.perf_counter()
    ep = {c: [] for c in cells}
    for pat, rho in cells:
        for seed in SEEDS:
            x = run_one(pat, rho, seed, calib, w)
            x.update(pattern=pat, rho=rho, seed=seed)
            ep[(pat, rho)].append(x)
        print(f"  {pat:9} rho={rho:<4g} done  {time.perf_counter() - t0:.0f}s", flush=True)
    wall = time.perf_counter() - t0

    rng = random.Random(BOOT_SEED)
    res = {"date": "2026-11-17", "kind": "exploratory (no verdict)", "policy_sha256": sha,
           "conditions": {"policies": ["ETA(w=1.0)", "CapacityETA(w=1.0)"], "seeds": [SEEDS[0], SEEDS[-1]],
                          "split": SPLIT, "cells": [list(c) for c in cells], "warmup_s": C.WARMUP_S,
                          "measure_s": C.MEASURE_S, "drain_cap_s": C.DRAIN_CAP_S, "check": True,
                          "calibration": "results/calibration_v2.json",
                          "aggregation": "simple mean of per-episode values over 120 episodes",
                          "bootstrap": {"unit": "seed within cell (paired)", "n": N_BOOT, "seed": BOOT_SEED}},
           "wall_s": wall}
    res["overall"] = summarize(ep, cells, rng)
    pats = list(dict.fromkeys(p for p, _ in cells))
    res["by_pattern"] = {p: summarize(ep, [c for c in cells if c[0] == p], rng) for p in pats}
    res["by_cell"] = {}
    for c in cells:
        xs = ep[c]
        e = statistics.fmean(x["ETA"]["mean_wait"] for x in xs)
        k = statistics.fmean(x["CAP"]["mean_wait"] for x in xs)
        res["by_cell"][f"{c[0]}|{c[1]:g}"] = {"ETA": e, "CAP": k, "improvement": 1 - k / e,
                                              "dec_full_cap": sum(x["CAP"]["dec_full"] for x in xs),
                                              "disagree_cap_run": sum(x["CAP"]["disagree_with_other"] for x in xs),
                                              "n_dec_cap_run": sum(x["CAP"]["n_dec"] for x in xs)}
    allx = [x for c in cells for x in ep[c]]
    res["decisions"] = {
        pol: {"n": sum(x[pol]["n_dec"] for x in allx), "disagree_on_same_obs": sum(x[pol]["disagree_with_other"] for x in allx)}
        for pol in ("ETA", "CAP")}
    res["guard"] = {"n_projections_cap_run": sum(x["CAP"]["n_proj"] for x in allx),
                    "n_decisions_cap_run": sum(x["CAP"]["n_dec"] for x in allx),
                    "projections": {g: sum(x["CAP"]["guard_proj"][g] for x in allx) for g in (GUARD_OBSERVED, GUARD_PROJECTED)},
                    "decisions": {g: sum(x["CAP"]["guard_dec"][g] for x in allx) for g in (GUARD_OBSERVED, GUARD_PROJECTED)},
                    "projections_full_seen": sum(x["CAP"]["n_full_proj"] for x in allx),
                    "projections_with_bypass": sum(x["CAP"]["bypass_proj"] for x in allx),
                    "decisions_full_seen": sum(x["CAP"]["dec_full"] for x in allx)}
    res["timing_ms"] = {}
    for pol in ("ETA", "CAP"):
        ts = sorted(t for x in allx for t in x[pol]["times_s"])
        res["timing_ms"][pol] = {"n": len(ts), "median": 1000 * ts[len(ts) // 2], "p95": 1000 * ts[int(0.95 * len(ts))],
                                 "mean": 1000 * statistics.fmean(ts)}
    res["episodes"] = [{k: v for k, v in x.items() if k not in ("ETA", "CAP")} |
                       {pol: {k: v for k, v in x[pol].items() if k != "times_s"} for pol in ("ETA", "CAP")}
                       for x in allx]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)

    o = res["overall"]
    print(f"wall {wall:.0f}s -> {OUT}")
    print(f"mean wait ETA {o['ETA']['mean_wait']:.3f}  CAP {o['CAP']['mean_wait']:.3f}  impr {100 * o['improvement']:+.2f}% "
          f"CI[{100 * o['ci95_improvement'][0]:+.2f}, {100 * o['ci95_improvement'][1]:+.2f}]  "
          f"diff {o['mean_diff_s']:+.3f}s CI[{o['ci95_diff_s'][0]:+.3f}, {o['ci95_diff_s'][1]:+.3f}]")


if __name__ == "__main__":
    main()
