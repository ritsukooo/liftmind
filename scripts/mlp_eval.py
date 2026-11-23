"""학생 MLP 학습·선택·비교 (venv python으로 실행: .venv\\Scripts\\python.exe).

  train    : 변형 (a) 무가중, (b) 비용차 가중 학습 -> 검증 데이터 교사 일치도 + 검증 시드 시뮬레이션으로 선택
  compare  : 비교 시드 30000-30009 x 12셀, ETA / 교사 / 학생 1회 실행
사전 등록: docs/experiment_log.md '학생 MLP 최소 타당성 실험'.
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import random
import statistics
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lmsim import config as C                                              # noqa: E402
from lmsim.cells import load_calibration, load_eta_w, rate_for, trained_cells  # noqa: E402
from lmsim.mlp import MLP, StudentPolicy, resolve_result_path, to_result_relpath  # noqa: E402
from lmsim.policies import ETA                                             # noqa: E402
from lmsim.rollout import Rollout                                          # noqa: E402
from lmsim.scenario import derive_rng, generate                            # noqa: E402
from lmsim.sim import Simulator                                            # noqa: E402
from lmsim.student_features import FEATURE_DIM, features, swap_ab          # noqa: E402

D = os.path.join(ROOT, "results", "mlp")
WORKERS = 10
VAL_SEEDS = range(20000, 20005)
CMP_SEEDS = range(30000, 30010)
K, H = 16, 90.0


def load_rows(name):
    with open(os.path.join(D, f"data_{name}.jsonl"), encoding="utf-8") as f:
        return [json.loads(l) for l in f]


def to_xy(rows, augment, weighted):
    X, t, w = [], [], []
    for r in rows:
        tgt = 1.0 if r["y"] == 0 else 0.0
        wt = 0.2 + min(abs(r["cost"][0] - r["cost"][1]), 20.0) / 20.0 if weighted else 1.0
        X.append(r["x"]); t.append(tgt); w.append(wt)
        if augment:
            X.append(swap_ab(r["x"])); t.append(1.0 - tgt); w.append(wt)
    return np.array(X), np.array(t), np.array(w)


def imitation(model, rows):
    X = np.array([r["x"] for r in rows])
    pred = np.where(model.proba(X) >= 0.5, 0, 1)
    y = np.array([r["y"] for r in rows])
    eta = np.array([r["eta"] for r in rows])
    over = np.array([r["cat"] == "override" for r in rows])
    return {"acc": float((pred == y).mean()), "acc_override": float((pred[over] == y[over]).mean()),
            "acc_non_override": float((pred[~over] == y[~over]).mean()),
            "always_eta_acc": float((eta == y).mean()), "override_frac": float(over.mean()),
            "student_agrees_eta": float((pred == eta).mean())}


def sim_task(task):
    pol_name, model_path, pat, rho, seed, split = task
    calib, w = load_calibration(), load_eta_w()
    sc = generate(pat, rate_for(pat, rho, calib), seed, split)
    if pol_name == "ETA":
        pol = ETA(w)
    elif pol_name == "teacher":
        pol = Rollout(K=K, H=H, base_w=w, seed=derive_rng("teacher-seed", pat, rho, seed).randrange(2 ** 31))
    else:
        pol = StudentPolicy(MLP.load(model_path))
    r = Simulator(sc, pol).run()
    return {"policy": pol_name, "pattern": pat, "rho": rho, "seed": seed, "digest": r.scenario_digest,
            "mean_wait": r.metrics["mean_wait"], "p95": r.metrics["p95_wait"], "ride": r.metrics["mean_ride"],
            "gt60": r.metrics["frac_wait_gt60"], "unfinished": r.unfinished,
            "policy_s": r.policy_s, "n_dec": r.n_decisions, "wall_s": r.wall_s}


def run_sims(tasks):
    with mp.Pool(WORKERS) as pool:
        return pool.map(sim_task, tasks, chunksize=1)


def agg(res, pol, key):
    return statistics.fmean(x[key] for x in res if x["policy"] == pol)


def boot(res, a, b, n_boot=10000, seed=20261112):
    cells = trained_cells()
    va = {c: [x["mean_wait"] for x in sorted((x for x in res if x["policy"] == a and (x["pattern"], x["rho"]) == c),
                                               key=lambda x: x["seed"])] for c in cells}
    vb = {c: [x["mean_wait"] for x in sorted((x for x in res if x["policy"] == b and (x["pattern"], x["rho"]) == c),
                                               key=lambda x: x["seed"])] for c in cells}
    rng, vals = random.Random(seed), []
    for _ in range(n_boot):
        sa = sb = 0.0
        for c in cells:
            n = len(va[c])
            for _ in range(n):
                i = rng.randrange(n)
                sa += va[c][i]
                sb += vb[c][i]
        vals.append(1 - sa / sb)
    vals.sort()
    return [vals[int(0.025 * n_boot)], vals[int(0.975 * n_boot) - 1]]


def train():
    sel_path = os.path.join(D, "selection.json")
    if os.path.exists(sel_path):
        sys.exit("selection exists")
    tr, va = load_rows("train"), load_rows("val")
    assert len(tr[0]["x"]) == FEATURE_DIM
    Xv = np.array([r["x"] for r in va])
    tv = np.array([1.0 if r["y"] == 0 else 0.0 for r in va])
    out = {"n_train": len(tr), "n_val": len(va), "feature_dim": FEATURE_DIM, "variants": {}}
    for name, weighted in (("a", False), ("b", True)):
        X, t, w = to_xy(tr, augment=True, weighted=weighted)
        m = MLP((FEATURE_DIM, 32, 16, 1), seed=0)
        t0 = time.perf_counter()
        hist = m.fit(X, t, w, epochs=30, X_val=Xv, t_val=tv)
        path = os.path.join(D, f"student_{name}.json")
        m.save(path)
        out["variants"][name] = {"train_s": time.perf_counter() - t0, "val_acc_by_epoch": hist,
                                 "train_imitation": imitation(m, tr), "val_imitation": imitation(m, va),
                                 "path": to_result_relpath(path)}         # 저장소 기준 상대 경로로 기록
        print(f"variant {name}: train {out['variants'][name]['train_s']:.1f}s  "
              f"val imitation {out['variants'][name]['val_imitation']}")
    tasks = [("ETA", None, p, r, s, "mlp_val") for p, r in trained_cells() for s in VAL_SEEDS]
    tasks += [(f"student_{n}", resolve_result_path(out["variants"][n]["path"]), p, r, s, "mlp_val")
              for n in ("a", "b") for p, r in trained_cells() for s in VAL_SEEDS]
    res = run_sims(tasks)
    m_eta = agg(res, "ETA", "mean_wait")
    for n in ("a", "b"):
        mw = agg(res, f"student_{n}", "mean_wait")
        out["variants"][n]["val_sim"] = {"mean_wait": mw, "eta_mean_wait": m_eta, "improvement": 1 - mw / m_eta,
                                         "p95": agg(res, f"student_{n}", "p95"), "ride": agg(res, f"student_{n}", "ride")}
        print(f"variant {n}: val sim wait {mw:.3f} vs ETA {m_eta:.3f} -> {100 * (1 - mw / m_eta):+.2f}%")
    wa, wb = out["variants"]["a"]["val_sim"]["mean_wait"], out["variants"]["b"]["val_sim"]["mean_wait"]
    out["selected"] = "b" if wb < wa * (1 - 0.005) else "a"
    with open(sel_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"selected variant: {out['selected']}")


def compare():
    out_path = os.path.join(D, "compare.json")
    if os.path.exists(out_path):
        sys.exit("compare already done (1회만)")
    with open(os.path.join(D, "selection.json"), encoding="utf-8") as f:
        sel = json.load(f)
    mpath = resolve_result_path(sel["variants"][sel["selected"]]["path"])
    tasks = [(pol, mpath if pol == "student" else None, p, r, s, "mlp_cmp")
             for pol in ("teacher", "student", "ETA") for p, r in trained_cells() for s in CMP_SEEDS]
    t0 = time.perf_counter()
    res = run_sims(tasks)
    wall = time.perf_counter() - t0
    for c in trained_cells():
        ds = {pol: [x["digest"] for x in sorted((x for x in res if x["policy"] == pol and (x["pattern"], x["rho"]) == c),
                                                key=lambda x: x["seed"])] for pol in ("ETA", "teacher", "student")}
        assert ds["ETA"] == ds["teacher"] == ds["student"]
    e = {k: agg(res, "ETA", k) for k in ("mean_wait", "p95", "ride", "gt60")}
    summ = {"ETA": e}
    for pol in ("teacher", "student"):
        s = {k: agg(res, pol, k) for k in ("mean_wait", "p95", "ride", "gt60")}
        s["improvement"] = 1 - s["mean_wait"] / e["mean_wait"]
        s["ci95"] = boot(res, pol, "ETA")
        s["p95_change"] = s["p95"] / e["p95"] - 1
        s["ride_change"] = s["ride"] / e["ride"] - 1
        s["ms_per_decision"] = 1000 * sum(x["policy_s"] for x in res if x["policy"] == pol) / \
            sum(x["n_dec"] for x in res if x["policy"] == pol)
        s["by_pattern"] = {p: 1 - statistics.fmean(x["mean_wait"] for x in res if x["policy"] == pol and x["pattern"] == p)
                           / statistics.fmean(x["mean_wait"] for x in res if x["policy"] == "ETA" and x["pattern"] == p)
                           for p in C.PATTERNS}
        summ[pol] = s
    summ["ETA"]["ms_per_decision"] = 1000 * sum(x["policy_s"] for x in res if x["policy"] == "ETA") / \
        sum(x["n_dec"] for x in res if x["policy"] == "ETA")
    summ["student_vs_teacher_gap_share"] = summ["student"]["improvement"] / summ["teacher"]["improvement"] \
        if summ["teacher"]["improvement"] > 0 else None
    # 순수 MLP 순전파 지연 (특징 추출 제외)
    m = MLP.load(mpath)
    x = np.zeros((1, FEATURE_DIM))
    t1 = time.perf_counter()
    for _ in range(2000):
        m.proba(x)
    summ["mlp_forward_ms"] = (time.perf_counter() - t1) / 2000 * 1000
    summ["wall_s"] = wall
    summ["selected_variant"] = sel["selected"]
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(summ, f, ensure_ascii=False, indent=1)
    print(f"ETA     wait {e['mean_wait']:.3f}  p95 {e['p95']:.2f}  ride {e['ride']:.2f}  >60 {100 * e['gt60']:.2f}%  "
          f"{summ['ETA']['ms_per_decision']:.3f} ms/dec")
    for pol in ("teacher", "student"):
        s = summ[pol]
        print(f"{pol:8} wait {s['mean_wait']:.3f} ({100 * s['improvement']:+.2f}% CI[{100 * s['ci95'][0]:+.2f},"
              f"{100 * s['ci95'][1]:+.2f}])  p95 {s['p95']:.2f} ({100 * s['p95_change']:+.1f}%)  ride {s['ride']:.2f} "
              f"({100 * s['ride_change']:+.1f}%)  >60 {100 * s['gt60']:.2f}%  {s['ms_per_decision']:.3f} ms/dec")
        print("         " + "  ".join(f"{p}:{100 * v:+.2f}%" for p, v in s["by_pattern"].items()))
    print(f"student keeps {100 * summ['student_vs_teacher_gap_share']:.0f}% of teacher improvement; "
          f"MLP forward {summ['mlp_forward_ms']:.4f} ms; wall {wall:.0f}s")


if __name__ == "__main__":
    {"train": train, "compare": compare}[sys.argv[1]]()
