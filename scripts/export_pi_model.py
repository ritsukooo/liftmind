"""MLP v2 -> Raspberry Pi 배포 묶음 (PC에서 venv python으로 실행). 학습·튜닝 없음.

산출물 (dist/liftmind_pi_bundle/ 및 .zip):
  model_v2.npz         가중치·편향·mu·sd·메타 (pickle 없음)
  golden_inputs.npz    고정 입력 305개와 PC 확률·선택
  golden_episodes.json 짧은 에피소드 2개의 시나리오 해시·결정 시퀀스·확률
  liftmind_infer.py, check_on_pi.py, README_PI.md
  lmsim/ (시뮬레이터·특징 추출에 필요한 모듈만)
  manifest.json        모든 파일 SHA-256
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import zipfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "deploy"))

from lmsim import config as C                       # noqa: E402
from lmsim.cells import load_calibration, rate_for  # noqa: E402
from lmsim.mlp import MLP, resolve_result_path      # noqa: E402
from lmsim.scenario import generate                 # noqa: E402
from lmsim.sim import Simulator                     # noqa: E402
from lmsim.student_features import CAR_DIM, FEATURE_DIM  # noqa: E402
from liftmind_infer import FORMAT_VERSION, NpzMLP, PiStudentPolicy  # noqa: E402

OUT = os.path.join(ROOT, "dist", "liftmind_pi_bundle")
LMSIM_FILES = ("__init__.py", "config.py", "motion.py", "observation.py", "policies.py", "scenario.py",
               "sim.py", "validate.py", "student_features.py")
EPISODES = (("general_rho0.8", "general", 0.8, 60090), ("down_peak_rho0.6", "down_peak", 0.6, 60091))
EP_DUR = 600.0


def feature_names():
    names = ["call_floor", "call_dir"]
    for car in "AB":
        names += [f"{car}_{n}" for n in ("pos", "rel_pos", "dir_up", "dir_down", "dir_idle",
                                         "door_closed", "door_moving", "door_open", "load")]
        names += [f"{car}_cc{k}" for k in range(1, 11)] + [f"{car}_up{k}" for k in range(1, 11)] + \
                 [f"{car}_dn{k}" for k in range(1, 11)]
        names += [f"{car}_eta_new", f"{car}_eta_cost", f"{car}_n_stops"]
    names += ["wait_max_age", "wait_mean_age", "n_calls"] + [f"pat_{p}" for p in C.PATTERNS] + \
             ["est_rate", "time"]
    assert len(names) == FEATURE_DIM and len(names[2:2 + CAR_DIM]) == CAR_DIM
    return names


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def main():
    with open(os.path.join(ROOT, "results", "mlp_v2", "selection.json"), encoding="utf-8") as f:
        sel = json.load(f)
    src = resolve_result_path(sel["variants"][sel["selected"]]["path"])
    m = MLP.load(src)
    assert tuple(m.sizes) == (FEATURE_DIM, 32, 16, 1)
    names = feature_names()
    const = [names[i] for i in np.where(m.sd <= 1e-6)[0]]
    # 학습 데이터에서 상수였던 특징은 구조상 항상 0이어야 한다 (1층 하행, 최상층 상행 호출은 존재 불가)
    assert set(const) <= {"A_up10", "A_dn1", "B_up10", "B_dn1"}, const
    assert np.all(m.mu[m.sd <= 1e-6] == 0.0)

    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, "lmsim"))
    model_path = os.path.join(OUT, "model_v2.npz")
    arrays = {"format_version": np.array(FORMAT_VERSION), "model_id": np.array("mlp_v2_variant_b"),
              "n_layers": np.array(len(m.W)), "feature_dim": np.array(FEATURE_DIM),
              "threshold": np.array(0.5), "mu": m.mu.astype("<f8"), "sd": m.sd.astype("<f8"),
              "feature_names": np.array(names)}
    for i, (W, b) in enumerate(zip(m.W, m.b)):
        arrays[f"W{i}"] = W.astype("<f8")
        arrays[f"b{i}"] = b.astype("<f8")
    np.savez(model_path, **arrays)
    dm = NpzMLP(model_path)

    # 고정 입력: 검증 데이터(20010-20014) 특징 300개 + 극단값 5개
    with open(os.path.join(ROOT, "results", "mlp", "data_val2.jsonl"), encoding="utf-8") as f:
        X = [json.loads(next(f))["x"] for _ in range(300)]
    X = np.array(X, dtype="<f8")
    extremes = np.array([np.zeros(FEATURE_DIM), np.ones(FEATURE_DIM), -np.ones(FEATURE_DIM),
                         m.mu, m.mu + 3 * m.sd], dtype="<f8")
    X = np.vstack([X, extremes])
    p_ref = m.proba(X)
    p_dep = dm.proba(X)
    assert np.array_equal(p_ref, p_dep), float(np.max(np.abs(p_ref - p_dep)))
    choice = np.where(p_dep >= 0.5, 0, 1)
    np.savez(os.path.join(OUT, "golden_inputs.npz"), X=X, p=p_dep.astype("<f8"), choice=choice.astype("<i8"))

    calib = load_calibration()
    eps = []
    for name, pat, rho, seed in EPISODES:
        rate = rate_for(pat, rho, calib)
        sc = generate(pat, rate, seed, "dev", duration_s=EP_DUR)
        pol = PiStudentPolicy(dm, record=True)
        r = Simulator(sc, pol, warmup_s=0.0, measure_s=EP_DUR, record_decisions=True).run()
        eps.append({"name": name, "pattern": pat, "rate_per_min": rate, "seed": seed, "split": "dev",
                    "duration_s": EP_DUR, "warmup_s": 0.0, "measure_s": EP_DUR, "digest": sc.digest(),
                    "decisions": [[t, list(k), car] for t, k, car in r.decisions], "probs": pol.probs,
                    "mean_wait": r.metrics["mean_wait"],
                    "pc_ms_per_decision": 1000 * r.policy_s / max(1, r.n_decisions)})
    with open(os.path.join(OUT, "golden_episodes.json"), "w", encoding="utf-8") as f:
        json.dump(eps, f)

    for fn in ("liftmind_infer.py", "check_on_pi.py", "README_PI.md"):
        shutil.copy2(os.path.join(ROOT, "deploy", fn), os.path.join(OUT, fn))
    for fn in LMSIM_FILES:
        shutil.copy2(os.path.join(ROOT, "lmsim", fn), os.path.join(OUT, "lmsim", fn))
    files = sorted(os.path.relpath(os.path.join(d, fn), OUT).replace("\\", "/")
                   for d, _, fs in os.walk(OUT) for fn in fs)
    man = {"model_source": os.path.relpath(src, ROOT).replace("\\", "/"), "format_version": FORMAT_VERSION,
           "constant_features_in_training": const, "sha256": {p: sha256(os.path.join(OUT, p)) for p in files}}
    with open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(man, f, indent=1)
    zpath = OUT + ".zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files + ["manifest.json"]:
            z.write(os.path.join(OUT, p), "liftmind_pi_bundle/" + p)
    print(f"model {src} -> {model_path}")
    print(f"constant features (structurally zero): {const}")
    print(f"golden inputs {len(X)}: max|p_ref-p_npz| = 0 (exact), choices A={int((choice == 0).sum())} "
          f"B={int((choice == 1).sum())}, near-threshold(<1e-6) {int(np.sum(np.abs(p_dep - 0.5) < 1e-6))}")
    for e in eps:
        print(f"episode {e['name']}: {len(e['decisions'])} decisions, digest {e['digest']}, "
              f"{e['pc_ms_per_decision']:.3f} ms/decision on PC")
    print(f"bundle: {OUT} ({len(files) + 1} files), zip {zpath} ({os.path.getsize(zpath) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
