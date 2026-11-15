"""최종 테스트 (사전 등록: docs/experiment_log.md '2026-11-09 최종 테스트').

  python scripts/final_test.py pilot   # 검증 시드 실행시간 파일럿 -> 규모(A/B/C) 결정
  python scripts/final_test.py run     # 봉인 테스트 1회 실행 + 공식 판정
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

from lmsim import config as C                                         # noqa: E402
from lmsim.cells import load_calibration, load_eta_w, rate_for, trained_cells, unseen_cells  # noqa: E402
from lmsim.policies import ETA                                        # noqa: E402
from lmsim.rollout import Rollout                                     # noqa: E402
from lmsim.scenario import derive_rng, generate                       # noqa: E402
from lmsim.sim import Simulator                                       # noqa: E402

K, H = 16, 90.0
WORKERS = 10
SAFETY = C.TEST_SAFETY_FACTOR      # 1.2
BUDGET_H = C.TEST_TIME_BUDGET_H    # 5.0
N_BOOT, BOOT_SEED = 10_000, 20261111
RES = os.path.join(ROOT, "results")
PILOT_PATH = os.path.join(RES, "final_pilot.json")
EP_PATH = os.path.join(RES, "final_test_episodes.jsonl")
OUT = os.path.join(RES, "final_test.json")
PILOT_SEEDS = range(C.SEED_RANGES["val"][0], C.SEED_RANGES["val"][0] + C.PILOT_SEEDS_PER_CELL)


def work(task):
    pol_name, pat, rho, seed, split, measure_s = task
    calib, w = load_calibration(), load_eta_w()
    assert w == 1.0
    sc = generate(pat, rate_for(pat, rho, calib), seed, split,
                  duration_s=C.WARMUP_S + measure_s, allow_sealed=split.startswith("test"))
    if pol_name == "ETA":
        pol = ETA(w)
    else:
        pol = Rollout(K=K, H=H, base_w=w, seed=derive_rng("teacher-seed", pat, rho, seed).randrange(2 ** 31))
    t0 = time.perf_counter()
    r = Simulator(sc, pol, measure_s=measure_s).run()
    cats = {c: sum(1 for x in pol.log if x[4] == c) for c in ("agree", "tie", "override")} \
        if pol_name != "ETA" else {}
    return {"policy": pol_name, "pattern": pat, "rho": rho, "seed": seed, "split": split,
            "digest": r.scenario_digest, "mean_wait": r.metrics["mean_wait"], "p95": r.metrics["p95_wait"],
            "ride": r.metrics["mean_ride"], "gt60": r.metrics["frac_wait_gt60"], "unfinished": r.unfinished,
            "n_measured": r.n_measured, "n_dec": r.n_decisions, "wall_s": time.perf_counter() - t0, "cats": cats}


def pilot():
    if os.path.exists(PILOT_PATH):
        sys.exit(f"{PILOT_PATH} exists; not overwriting.")
    cells = trained_cells() + unseen_cells()
    tasks = [("RO", p, r, s, "val", C.MEASURE_S) for p, r in cells for s in PILOT_SEEDS]
    tasks.sort(key=lambda t: -t[2])
    t0 = time.perf_counter()
    with mp.Pool(WORKERS) as pool:
        res = pool.map(work, tasks, chunksize=1)
    wall = time.perf_counter() - t0
    per_cell = {}
    for x in res:
        per_cell.setdefault((x["pattern"], x["rho"]), []).append(x["wall_s"])
    mean_t = {c: statistics.fmean(v) for c, v in per_cell.items()}
    est, chosen = {}, None
    for tier, (st, su, meas) in C.TEST_TIERS.items():
        scale = meas / C.MEASURE_S
        sec = sum(mean_t[c] * st * scale for c in trained_cells()) + \
            sum(mean_t[c] * su * scale for c in unseen_cells())
        n_eta = len(trained_cells()) * st + len(unseen_cells()) * su
        sec = sec / WORKERS * SAFETY + n_eta * 0.3 / WORKERS
        est[tier] = sec / 3600
        if chosen is None and est[tier] <= BUDGET_H:
            chosen = tier
    out = {"pilot_seeds": [PILOT_SEEDS[0], PILOT_SEEDS[-1]], "episodes": len(res), "workers": WORKERS,
           "safety": SAFETY, "budget_h": BUDGET_H, "pilot_wall_s": wall,
           "mean_episode_s": {f"{p}|{r:g}": v for (p, r), v in mean_t.items()},
           "estimate_h": est, "tier": chosen or "postpone"}
    os.makedirs(RES, exist_ok=True)
    with open(PILOT_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"pilot wall {wall:.0f}s, 60 episodes")
    for (p, r), v in sorted(mean_t.items()):
        print(f"  {p:10} rho={r:<4g} mean episode {v:6.1f}s")
    print("estimate h: " + ", ".join(f"{k}={v:.2f}" for k, v in est.items()) + f"  -> tier {out['tier']}")


def load_done():
    done = {}
    if os.path.exists(EP_PATH):
        with open(EP_PATH, encoding="utf-8") as f:
            for line in f:
                x = json.loads(line)
                done[(x["policy"], x["pattern"], x["rho"], x["seed"])] = x
    return done


def boot(ep_r, ep_e, cells, rng):
    vals = []
    n = {c: len(ep_r[c]) for c in cells}
    for _ in range(N_BOOT):
        sa = sb = 0.0
        for c in cells:
            xa, xb, m = ep_r[c], ep_e[c], n[c]
            for _ in range(m):
                i = rng.randrange(m)
                sa += xa[i]
                sb += xb[i]
        vals.append(1 - sa / sb)
    vals.sort()
    return [vals[int(0.025 * N_BOOT)], vals[int(0.975 * N_BOOT) - 1]]


def summarize(ep, cells, rng):
    def agg(pol, key, cs):
        return statistics.fmean(x[key] for c in cs for x in ep[pol][c])
    s = {}
    for pol in ("ETA", "RO"):
        s[pol] = {k: agg(pol, k, cells) for k in ("mean_wait", "p95", "ride", "gt60")}
        s[pol]["unfinished"] = sum(x["unfinished"] for c in cells for x in ep[pol][c])
    s["improvement"] = 1 - s["RO"]["mean_wait"] / s["ETA"]["mean_wait"]
    mw = {pol: {c: [x["mean_wait"] for x in ep[pol][c]] for c in cells} for pol in ("ETA", "RO")}
    s["ci95"] = boot(mw["RO"], mw["ETA"], cells, rng)
    s["p95_change"] = s["RO"]["p95"] / s["ETA"]["p95"] - 1
    s["ride_change"] = s["RO"]["ride"] / s["ETA"]["ride"] - 1
    pats = sorted({c[0] for c in cells}, key=C.PATTERNS.index)
    s["by_pattern"] = {}
    for p in pats:
        cs = [c for c in cells if c[0] == p]
        e, r = agg("ETA", "mean_wait", cs), agg("RO", "mean_wait", cs)
        s["by_pattern"][p] = {"ETA": e, "RO": r, "improvement": 1 - r / e, "ci95": boot(mw["RO"], mw["ETA"], cs, rng),
                              "p95_change": agg("RO", "p95", cs) / agg("ETA", "p95", cs) - 1}
    s["by_cell"] = {f"{p}|{r:g}": {"ETA": agg("ETA", "mean_wait", [(p, r)]), "RO": agg("RO", "mean_wait", [(p, r)]),
                                   "improvement": 1 - agg("RO", "mean_wait", [(p, r)]) / agg("ETA", "mean_wait", [(p, r)])}
                    for p, r in cells}
    s["cats"] = {k: sum(x["cats"][k] for c in cells for x in ep["RO"][c]) for k in ("agree", "tie", "override")}
    return s


def run_test():
    if os.path.exists(OUT):
        sys.exit(f"{OUT} exists; final test already done. Not repeating.")
    with open(PILOT_PATH, encoding="utf-8") as f:
        tier = json.load(f)["tier"]
    if tier not in C.TEST_TIERS:
        sys.exit(f"tier={tier}; not running.")
    st, su, meas = C.TEST_TIERS[tier]
    lo_t, lo_u = C.SEED_RANGES["test_trained"][0], C.SEED_RANGES["test_unseen"][0]
    seeds_t, seeds_u = range(lo_t, lo_t + st), range(lo_u, lo_u + su)
    tr, un = trained_cells(), unseen_cells()
    tasks = [(pol, p, r, s, "test_trained", meas) for pol in ("ETA", "RO") for p, r in tr for s in seeds_t] + \
            [(pol, p, r, s, "test_unseen", meas) for pol in ("ETA", "RO") for p, r in un for s in seeds_u]
    done = load_done()
    todo = [t for t in tasks if (t[0], t[1], t[2], t[3]) not in done]
    todo.sort(key=lambda t: (t[0] == "ETA", -t[2]))
    print(f"tier {tier}: episodes {len(tasks)} (done {len(tasks) - len(todo)}), workers {WORKERS}", flush=True)
    t0 = time.perf_counter()
    with mp.Pool(WORKERS) as pool, open(EP_PATH, "a", encoding="utf-8") as f:
        for i, x in enumerate(pool.imap_unordered(work, todo, chunksize=1), 1):
            f.write(json.dumps(x) + "\n")
            f.flush()
            if i % 100 == 0:
                print(f"  {i}/{len(todo)}  {time.perf_counter() - t0:.0f}s", flush=True)
    wall = time.perf_counter() - t0
    done = load_done()

    def table(cells, seeds):
        ep = {pol: {c: [done[(pol, c[0], c[1], s)] for s in seeds] for c in cells} for pol in ("ETA", "RO")}
        for c in cells:
            assert [x["digest"] for x in ep["ETA"][c]] == [x["digest"] for x in ep["RO"][c]]
        return ep

    rng = random.Random(BOOT_SEED)
    main = summarize(table(tr, seeds_t), tr, rng)
    ep_u = table(un, seeds_u)
    unseen = {f"{r:g}": summarize(ep_u, [c for c in un if c[1] == r], rng) for r in C.RHO_UNSEEN}
    checks = {
        "improvement_ge_8pct": main["improvement"] >= 0.08,
        "ci_lower_gt_3pct": main["ci95"][0] > 0.03,
        "patterns_ge_3pct_at_least_3": sum(v["improvement"] >= 0.03 for v in main["by_pattern"].values()) >= 3,
        "guard_p95": main["p95_change"] <= 0.05,
        "guard_ride": main["ride_change"] <= 0.05,
    }
    verdict = "PASS" if all(checks.values()) else "FAIL"
    out = {"date": "2026-11-09", "tier": tier, "seeds_trained": [seeds_t[0], seeds_t[-1]],
           "seeds_unseen": [seeds_u[0], seeds_u[-1]], "measure_s": meas, "workers": WORKERS,
           "config": {"rollout": {"K": K, "H": H, "tie_s": 0.5}, "eta_w": 1.0},
           "main": main, "unseen": unseen, "checks": checks, "verdict": verdict, "wall_s": wall}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    def show(name, s):
        e, r = s["ETA"], s["RO"]
        print(f"== {name}")
        print(f"  mean wait  ETA {e['mean_wait']:.3f}  RO {r['mean_wait']:.3f}  impr {100 * s['improvement']:+.2f}% "
              f"CI[{100 * s['ci95'][0]:+.2f}, {100 * s['ci95'][1]:+.2f}]")
        print(f"  p95        ETA {e['p95']:.2f}  RO {r['p95']:.2f}  ({100 * s['p95_change']:+.2f}%)")
        print(f"  ride       ETA {e['ride']:.2f}  RO {r['ride']:.2f}  ({100 * s['ride_change']:+.2f}%)")
        print(f"  >60s       ETA {100 * e['gt60']:.2f}%  RO {100 * r['gt60']:.2f}%   unfinished {e['unfinished']}/{r['unfinished']}")
        for p, v in s["by_pattern"].items():
            print(f"  {p:10} ETA {v['ETA']:6.2f} RO {v['RO']:6.2f} impr {100 * v['improvement']:+6.2f}% "
                  f"CI[{100 * v['ci95'][0]:+.2f}, {100 * v['ci95'][1]:+.2f}]  p95 {100 * v['p95_change']:+.1f}%")
        print("  cells: " + "  ".join(f"{k}:{100 * v['improvement']:+.1f}%" for k, v in s["by_cell"].items()))
        print(f"  decisions {s['cats']}")

    show(f"TRAINED (official, tier {tier}, seeds {seeds_t[0]}-{seeds_t[-1]})", main)
    for r, s in unseen.items():
        show(f"UNSEEN rho={r} (report only)", s)
    print("checks: " + ", ".join(f"{k}={v}" for k, v in checks.items()))
    print(f"VERDICT: {verdict}   wall {wall / 3600:.2f} h")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "pilot":
        pilot()
    elif mode == "run":
        run_test()
    else:
        sys.exit(__doc__)
