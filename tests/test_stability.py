"""안정성 판정 규칙 sanity: 저부하는 안정, 명백한 과부하는 불안정 (개발 시드만 사용)."""
import unittest

from lmsim import config as C
from lmsim import stability as S
from lmsim.policies import ETA
from lmsim.scenario import generate
from lmsim.sim import Simulator

DEV = C.SEED_RANGES["dev"][0]


def judge(rate):
    vs = []
    for s in range(DEV + 10, DEV + 10 + S.N_SEEDS):
        sim = Simulator(generate("general", rate, s, "dev"), ETA(1.0))
        vs.append(S.seed_verdict(sim, sim.run()))
    return S.rate_verdict(vs)


class TestStabilityRule(unittest.TestCase):
    def test_low_load_stable(self):
        v = judge(3.0)
        self.assertTrue(v["stable"], v)
        self.assertEqual(v["unfinished"], 0)

    def test_overload_unstable(self):
        v = judge(40.0)
        self.assertFalse(v["stable"])
        self.assertGreater(v["mean_G"], 10)

    def test_requires_ten_seeds(self):
        with self.assertRaises(ValueError):
            S.rate_verdict([])


if __name__ == "__main__":
    unittest.main()
