"""Rollout K·H 선택 (사전 등록: docs/experiment_log.md '2026-11-09 Rollout K·H 선택').

사용법:
  python scripts/select_kh.py pilot   # 개발 시드 60070 파일럿 + 예상 소요시간 판단
  python scripts/select_kh.py run     # 검증 시드 300 에피소드 x (ETA + 4후보), 선택·고정
봉인된 최종 테스트 시드는 사용하지 않는다.
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import random
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lmsim import config as C                                        # noqa: E402
from lmsim.cells import load_calibration, load_eta_w, rate_for, trained_cells  # noqa: E402
from lmsim.policies import ETA                                       # noqa: E402
from lmsim.rollout import Rollout                                    # noqa: E402
from lmsim.scenario import derive_rng, generate                      # noqa: E402
from lmsim.sim import run                                            # noqa: E402

CANDIDATES = ((8, 90.0), (8, 150.0), (16, 90.0), (16, 150.0))
WORKERS = 10
SAFETY = 1.3
BUDGET_H = 4.0
TIE_REL = 0.005
GUARD = 0.05
N_BOOT, BOOT_SEED = 10_000, 20261110
PILOT_SEED = 60070
VAL_SEEDS = range(C.SEED_RANGES["val"][0], C.SEED_RANGES["val"][0] + C.VAL_SEEDS_PER_CELL)
RES = os.path.join(ROOT, "results")
EP_PATH = os.path.join(RES, "kh_val_episodes.jsonl")
PILOT_PATH = os.path.join(RES, "kh_pilot.json")
OUT = os.path.join(RES, "kh_selection.json")


def cand_key(c):
    return "ETA" if c is None else f"K{c[0]}_H{c[1]:g}"


def work(task):
    """한 에피소드 실행. task = (cand | None, pattern, rho, seed, split)."""
    cand, pat, rho, seed, split = task
    calib, w = load_calibration(), load_eta_w()
    sc = generate(pat, rate_for(pat, rho, calib), seed, split)
    t0 = time.perf_counter()
    if cand is None:
        r = run(sc, ETA(w))
        cats, dts = {}, []
    else:
        tseed = derive_rng("teacher-seed", pat, rho, seed).randrange(2 ** 31)
        pol = Rollout(K=cand[0], H=cand[1], base_w=w, seed=tseed)
        r = run(sc, pol)
        cats = {k: sum(1 for x in pol.log if x[4] == k) for k in ("agree", "tie", "override")}
        dts = [x[5] for x in pol.log]
    return {"cand": cand_key(cand), "pattern": pat, "rho": rho, "seed": seed, "split": split,
            "digest": r.scenario_digest, "mean_wait": r.metrics["mean_wait"], "p95": r.metrics["p95_wait"],
            "ride": r.metrics["mean_ride"], "unfinished": r.unfinished, "n_dec": r.n_decisions,
            "policy_s": r.policy_s, "wall_s": time.perf_counter() - t0, "cats": cats,
            "dec_med_ms": 1000 * statistics.median(dts) if dts else None,
            "dec_p95_ms": 1000 * sorted(dts)[int(0.95 * len(dts))] if dts else None}


def pilot():
    if os.path.exists(PILOT_PATH):
        sys.exit(f"{PILOT_PATH} exists; not overwriting.")
    tasks = [(c, p, r, PILOT_SEED, "dev") for c in CANDIDATES for p, r in trained_cells()]
    tasks.sort(key=lambda t: -t[0][0] * t[0][1] * (t[2] + 0.5))
    t0 = time.perf_counter()
    with mp.Pool(WORKERS) as pool:
        res = pool.map(work, tasks, chunksize=1)
    wall = time.perf_counter() - t0
    by = {}
    for x in res:
        by.setdefault(x["cand"], {})[f"{x['pattern']}|{x['rho']:g}"] = x["wall_s"]
    est_s = sum(v * C.VAL_SEEDS_PER_CELL for d in by.values() for v in d.values()) / WORKERS * SAFETY
    est_s += 300 * 0.5 / WORKERS        # ETA 300 에피소드 (무시 가능)
    out = {"pilot_seed": PILOT_SEED, "workers": WORKERS, "safety": SAFETY, "budget_h": BUDGET_H,
           "pilot_wall_s": wall, "episode_wall_s": by,
           "per_candidate_est_h": {k: sum(d.values()) * C.VAL_SEEDS_PER_CELL / WORKERS * SAFETY / 3600
                                   for k, d in by.items()},
           "estimate_h": est_s / 3600, "accept": est_s / 3600 <= BUDGET_H,
           "decision_ms": {k: {"median_of_medians": statistics.median(x["dec_med_ms"] for x in res if x["cand"] == k),
                               "max_p95": max(x["dec_p95_ms"] for x in res if x["cand"] == k)}
                           for k in by}}
    os.makedirs(RES, exist_ok=True)
    with open(PILOT_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"pilot wall {wall:.0f}s")
    for k, d in by.items():
        print(f"  {k:10} episode s: min {min(d.values()):5.1f} max {max(d.values()):5.1f} "
              f"sum {sum(d.values()):6.1f}  -> est {out['per_candidate_est_h'][k]:.2f} h  "
              f"dec ms med {out['decision_ms'][k]['median_of_medians']:.0f} p95max {out['decision_ms'][k]['max_p95']:.0f}")
    print(f"estimated validation wall = {out['estimate_h']:.2f} h (budget {BUDGET_H} h) -> accept={out['accept']}")


def load_done():
    done = {}
    if os.path.exists(EP_PATH):
        with open(EP_PATH, encoding="utf-8") as f:
            for line in f:
                x = json.loads(line)
                done[(x["cand"], x["pattern"], x["rho"], x["seed"])] = x
    return done


def boot_ci(a, b, cells, rng):
    """cell 층화 짝지은 부트스트랩: 1 - sum(a)/sum(b)."""
    n = len(VAL_SEEDS)
    vals = []
    for _ in range(N_BOOT):
        sa = sb = 0.0
        for c in cells:
            xa, xb = a[c], b[c]
            for _ in range(n):
                i = rng.randrange(n)
                sa += xa[i]
                sb += xb[i]
        vals.append(1 - sa / sb)
    vals.sort()
    return [vals[int(0.025 * N_BOOT)], vals[int(0.975 * N_BOOT) - 1]]


def select(summary):
    eta = summary["ETA"]
    elig = [k for k in summary if k != "ETA"
            and summary[k]["p95"] <= eta["p95"] * (1 + GUARD) and summary[k]["ride"] <= eta["ride"] * (1 + GUARD)]
    if not elig:
        return None, []
    best = min(summary[k]["M"] for k in elig)
    tied = [k for k in elig if summary[k]["M"] <= best * (1 + TIE_REL)]
    if len(tied) > 1:
        bp = min(summary[k]["p95"] for k in tied)
        tied = [k for k in tied if summary[k]["p95"] <= bp * (1 + TIE_REL)]
    kh = {cand_key(c): c for c in CANDIDATES}
    tied.sort(key=lambda k: (kh[k][0] * kh[k][1], kh[k][0]))
    return tied[0], elig


def run_validation():
    if os.path.exists(OUT):
        sys.exit(f"{OUT} exists; selection frozen.")
    with open(PILOT_PATH, encoding="utf-8") as f:
        if not json.load(f)["accept"]:
            sys.exit("pilot estimate exceeds budget; not running.")
    cells = trained_cells()
    all_tasks = [(c, p, r, s, "val") for c in (None,) + CANDIDATES for p, r in cells for s in VAL_SEEDS]
    done = load_done()
    todo = [t for t in all_tasks if (cand_key(t[0]), t[1], t[2], t[3]) not in done]
    todo.sort(key=lambda t: 0 if t[0] is None else -t[0][0] * t[0][1] * (t[2] + 0.5))
    print(f"episodes total {len(all_tasks)}, done {len(all_tasks) - len(todo)}, todo {len(todo)}", flush=True)
    t0 = time.perf_counter()
    with mp.Pool(WORKERS) as pool, open(EP_PATH, "a", encoding="utf-8") as f:
        for i, x in enumerate(pool.imap_unordered(work, todo, chunksize=1), 1):
            f.write(json.dumps(x) + "\n")
            f.flush()
            if i % 50 == 0:
                print(f"  {i}/{len(todo)} done, {time.perf_counter() - t0:.0f}s", flush=True)
    wall = time.perf_counter() - t0
    done = load_done()
    keys = ["ETA"] + [cand_key(c) for c in CANDIDATES]
    ep = {k: {(p, r): [done[(k, p, r, s)] for s in VAL_SEEDS] for p, r in cells} for k in keys}
    for k in keys:                                           # 동일 시나리오 확인
        for c in cells:
            assert [x["digest"] for x in ep[k][c]] == [x["digest"] for x in ep["ETA"][c]]
    summary = {}
    for k in keys:
        xs = [x for c in cells for x in ep[k][c]]
        s = {"M": statistics.fmean(x["mean_wait"] for x in xs), "p95": statistics.fmean(x["p95"] for x in xs),
             "ride": statistics.fmean(x["ride"] for x in xs), "unfinished": sum(x["unfinished"] for x in xs),
             "ep_wall_mean_s": statistics.fmean(x["wall_s"] for x in xs),
             "by_pattern": {p: statistics.fmean(x["mean_wait"] for c in cells if c[0] == p for x in ep[k][c])
                            for p in C.PATTERNS},
             "by_cell": {f"{p}|{r:g}": statistics.fmean(x["mean_wait"] for x in ep[k][(p, r)]) for p, r in cells}}
        if k != "ETA":
            s["dec_med_ms"] = statistics.median(x["dec_med_ms"] for x in xs)
            s["dec_p95_ms_max"] = max(x["dec_p95_ms"] for x in xs)
            s["cats"] = {c: sum(x["cats"][c] for x in xs) for c in ("agree", "tie", "override")}
        summary[k] = s
    rng = random.Random(BOOT_SEED)
    a_eta = {c: [x["mean_wait"] for x in ep["ETA"][c]] for c in cells}
    for k in keys[1:]:
        s, e = summary[k], summary["ETA"]
        s["improvement"] = 1 - s["M"] / e["M"]
        s["ci95"] = boot_ci({c: [x["mean_wait"] for x in ep[k][c]] for c in cells}, a_eta, cells, rng)
        s["p95_change"] = s["p95"] / e["p95"] - 1
        s["ride_change"] = s["ride"] / e["ride"] - 1
        s["by_pattern_impr"] = {p: 1 - s["by_pattern"][p] / e["by_pattern"][p] for p in C.PATTERNS}
    chosen, elig = select(summary)
    out = {"date": "2026-11-09", "candidates": [cand_key(c) for c in CANDIDATES], "eligible": elig,
           "selected": chosen, "summary": summary, "validation_wall_s": wall,
           "rule": "eligible: p95,ride <= ETA*1.05; argmin M; tie 0.5% -> p95 0.5% -> smaller K*H -> smaller K"}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    e = summary["ETA"]
    print(f"ETA: M {e['M']:.3f}  p95 {e['p95']:.2f}  ride {e['ride']:.2f}")
    for k in keys[1:]:
        s = summary[k]
        print(f"{k:10} M {s['M']:.3f} impr {100 * s['improvement']:+.2f}% CI[{100 * s['ci95'][0]:+.2f},"
              f"{100 * s['ci95'][1]:+.2f}]  p95 {s['p95']:.2f} ({100 * s['p95_change']:+.1f}%)  "
              f"ride {s['ride']:.2f} ({100 * s['ride_change']:+.1f}%)  dec ms {s['dec_med_ms']:.0f}/"
              f"{s['dec_p95_ms_max']:.0f}  ep {s['ep_wall_mean_s']:.1f}s  cats {s['cats']}")
        print("           " + "  ".join(f"{p}:{100 * v:+.2f}%" for p, v in s["by_pattern_impr"].items()))
    print(f"eligible {elig}  selected {chosen}  wall {wall / 3600:.2f} h")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "pilot":
        pilot()
    elif mode == "run":
        run_validation()
    else:
        sys.exit(__doc__)
