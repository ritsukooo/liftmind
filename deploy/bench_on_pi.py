"""Raspberry Pi에서 결정 한 번에 걸리는 시간을 잰다: ETA, 학생 MLP, 교사 Rollout (K = 16, H = 90).

  python3 bench_on_pi.py

같은 관측 60개를 세 방법에 똑같이 준다. 결과는 bench_report.json에 저장한다 (속도 측정이며 성능 판정이 아님).
"""
import json
import math
import os
import platform
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if not hasattr(statistics, "fmean"):        # Python 3.7에는 없음
    statistics.fmean = lambda values: math.fsum(values) / len(values)

import numpy as np  # noqa: E402

from demo.ai import load_ai  # noqa: E402
from lmsim.policies import ETA  # noqa: E402
from lmsim.rollout import Rollout  # noqa: E402
from lmsim.scenario import generate  # noqa: E402
from lmsim.sim import Simulator  # noqa: E402

N_OBS = 60


class Collect(object):
    name = "collect"

    def __init__(self):
        self.seen, self.eta = [], ETA(1.0)

    def assign(self, obs):
        self.seen.append(obs)
        return self.eta.assign(obs)


def measure(policy, observations):
    times = []
    for obs in observations:
        t0 = time.perf_counter()
        policy.assign(obs)
        times.append(1000 * (time.perf_counter() - t0))
    times.sort()
    return {"median_ms": times[len(times) // 2], "p95_ms": times[int(0.95 * len(times))], "max_ms": times[-1]}


def main():
    collect = Collect()
    # 개발 시드, 혼잡한 일반 교통 (분당 10.8명, 10분)
    Simulator(generate("general", 10.84, 60090, "dev", duration_s=600.0), collect, warmup_s=0, measure_s=600).run()
    observations = collect.seen[10:10 + N_OBS]
    report = {"python": sys.version.split()[0], "numpy": np.__version__, "machine": platform.machine(),
              "n": len(observations)}
    print("Python %s | NumPy %s | %s | %d decisions" % (report["python"], report["numpy"], report["machine"],
                                                        report["n"]))
    for label, policy in (("eta", ETA(1.0)), ("student", load_ai()), ("teacher", Rollout(16, 90.0, 1.0))):
        policy.assign(observations[0])      # 첫 호출 준비 시간 제외
        report[label] = measure(policy, observations)
        print("%-8s median %8.3f ms   p95 %8.3f ms   max %8.3f ms" % (
            label, report[label]["median_ms"], report[label]["p95_ms"], report[label]["max_ms"]))
    report["teacher_over_student"] = report["teacher"]["median_ms"] / report["student"]["median_ms"]
    print("teacher / student = %.0fx" % report["teacher_over_student"])
    with open(os.path.join(HERE, "bench_report.json"), "w") as f:
        json.dump(report, f, indent=1)


if __name__ == "__main__":
    main()
