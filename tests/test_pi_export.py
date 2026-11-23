"""Pi 배포 묶음: npz 모델이 원본 JSON 모델과 같은 확률을 내는지, pickle 없이 읽히는지. NumPy/묶음 없으면 건너뜀."""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUNDLE = os.path.join(ROOT, "dist", "liftmind_pi_bundle")

try:
    import numpy as np
    sys.path.insert(0, os.path.join(ROOT, "deploy"))
    from liftmind_infer import NpzMLP
    from lmsim.mlp import MLP
except ImportError:
    np = None


@unittest.skipIf(np is None or not os.path.exists(os.path.join(BUNDLE, "model_v2.npz")), "numpy or bundle missing")
class TestPiExport(unittest.TestCase):
    def test_npz_matches_source_model(self):
        with open(os.path.join(BUNDLE, "manifest.json"), encoding="utf-8") as f:
            src = os.path.join(ROOT, json.load(f)["model_source"])
        ref = MLP.load(src)
        dep = NpzMLP(os.path.join(BUNDLE, "model_v2.npz"))
        X = np.random.RandomState(3).randn(500, dep.feature_dim) * 2
        self.assertTrue(np.array_equal(ref.proba(X), dep.proba(X)))
        self.assertEqual(dep.threshold, 0.5)
        with np.load(os.path.join(BUNDLE, "model_v2.npz"), allow_pickle=False) as z:
            self.assertEqual(len(z["feature_names"]), dep.feature_dim)
            self.assertTrue(all(z[k].dtype != object for k in z.files))


if __name__ == "__main__":
    unittest.main()
