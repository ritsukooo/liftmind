"""Raspberry Pi에서 실행하는 호환성 검사 (설치·업데이트 없이 기존 Python 3 + NumPy 사용).

  python3 check_on_pi.py

검사:
  0. 환경 출력 (Python, NumPy, CPU 구조) 및 파일 무결성 (manifest.json의 SHA-256)
  1. 고정 입력 305개: PC 확률과의 최대 절대 오차 <= 1e-9, 선택(A/B) 완전 일치
  2. 짧은 에피소드 2개: 시나리오 해시 일치, 결정 시퀀스(시각·호출·차) 완전 일치
  3. 추론 시간 측정 (특징 계산 포함 / MLP만)
결과를 pi_report.json으로 저장하고, 모두 통과하면 종료 코드 0.
"""
import hashlib
import json
import os
import platform
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

from liftmind_infer import NpzMLP, PiStudentPolicy  # noqa: E402

TOL = 1e-9


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    rep = {"python": sys.version.split()[0], "numpy": np.__version__, "machine": platform.machine(),
           "platform": platform.platform(), "checks": {}}
    print("Python %s | NumPy %s | %s" % (rep["python"], rep["numpy"], rep["machine"]))

    with open(os.path.join(HERE, "manifest.json")) as f:
        man = json.load(f)
    bad = [p for p, h in man["sha256"].items() if sha256(os.path.join(HERE, p)) != h]
    rep["checks"]["integrity"] = {"ok": not bad, "mismatched": bad}
    print("[0] file integrity: %s" % ("OK" if not bad else "FAIL %s" % bad))

    model = NpzMLP(os.path.join(HERE, "model_v2.npz"))
    with np.load(os.path.join(HERE, "golden_inputs.npz"), allow_pickle=False) as g:
        X, p_pc, c_pc = np.array(g["X"]), np.array(g["p"]), np.array(g["choice"])
    p = model.proba(X)
    c = np.where(p >= model.threshold, 0, 1)
    err = float(np.max(np.abs(p - p_pc)))
    near = int(np.sum(np.abs(p_pc - model.threshold) < 1e-6))
    ok1 = err <= TOL and bool(np.all(c == c_pc))
    rep["checks"]["golden_inputs"] = {"ok": ok1, "n": int(len(X)), "max_abs_err": err,
                                      "choice_mismatch": int(np.sum(c != c_pc)), "near_threshold": near}
    print("[1] golden inputs n=%d max|dp|=%.3e choice mismatch=%d -> %s"
          % (len(X), err, int(np.sum(c != c_pc)), "OK" if ok1 else "FAIL"))

    from lmsim.scenario import generate
    from lmsim.sim import Simulator
    with open(os.path.join(HERE, "golden_episodes.json")) as f:
        eps = json.load(f)
    ep_ok, ep_rep, dec_times = True, [], []
    for e in eps:
        sc = generate(e["pattern"], e["rate_per_min"], e["seed"], e["split"], duration_s=e["duration_s"])
        pol = PiStudentPolicy(model, record=True)
        sim = Simulator(sc, pol, warmup_s=e["warmup_s"], measure_s=e["measure_s"], record_decisions=True)
        r = sim.run()
        dec = [[t, list(k), car] for t, k, car in r.decisions]
        same_digest = sc.digest() == e["digest"]
        same_dec = dec == e["decisions"]
        dp = max(abs(a - b) for a, b in zip(pol.probs, e["probs"])) if len(pol.probs) == len(e["probs"]) else None
        ok = same_digest and same_dec
        ep_ok = ep_ok and ok
        if r.n_decisions:
            dec_times.append(r.policy_s / r.n_decisions)
        ep_rep.append({"name": e["name"], "digest_ok": same_digest, "decisions_ok": same_dec,
                       "n_decisions": r.n_decisions, "max_abs_prob_err": dp, "mean_wait": r.metrics["mean_wait"],
                       "expected_mean_wait": e["mean_wait"]})
        print("[2] episode %s: digest %s, decisions %s (n=%d), max|dp|=%s"
              % (e["name"], "OK" if same_digest else "DIFF", "OK" if same_dec else "DIFF", r.n_decisions, dp))
    rep["checks"]["golden_episodes"] = {"ok": ep_ok, "episodes": ep_rep}

    x1 = X[:1]
    t0 = time.perf_counter()
    for _ in range(1000):
        model.proba(x1)
    rep["timing"] = {"mlp_forward_ms": (time.perf_counter() - t0) / 1000 * 1000,
                     "policy_ms_per_decision_incl_features": 1000 * sum(dec_times) / max(1, len(dec_times))}
    print("[3] MLP forward %.4f ms, per decision incl. features %.3f ms"
          % (rep["timing"]["mlp_forward_ms"], rep["timing"]["policy_ms_per_decision_incl_features"]))

    all_ok = all(v["ok"] for v in rep["checks"].values())
    rep["all_ok"] = all_ok
    with open(os.path.join(HERE, "pi_report.json"), "w") as f:
        json.dump(rep, f, indent=1)
    print("RESULT: %s (pi_report.json saved)" % ("PASS" if all_ok else "FAIL"))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
