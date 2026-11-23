"""MLP 기본 동작: 학습 가능성, JSON 왕복. NumPy가 없는 시스템 Python에서는 건너뜀."""
import os
import tempfile
import unittest

import json

try:
    import numpy as np
    from lmsim.mlp import MLP, REPO_ROOT, resolve_result_path, to_result_relpath
except ImportError:          # 시스템 Python (NumPy 없음)
    np = None


@unittest.skipIf(np is None, "numpy not installed")
class TestResultPath(unittest.TestCase):
    def expect(self, *rel):
        return os.path.realpath(os.path.join(REPO_ROOT, "results", *rel))

    def test_relative_paths(self):
        self.assertEqual(resolve_result_path("results/mlp_v2/student_b.json"),
                         self.expect("mlp_v2", "student_b.json"))
        self.assertEqual(resolve_result_path("results\\mlp\\student_a.json"), self.expect("mlp", "student_a.json"))
        self.assertEqual(to_result_relpath("results\\mlp\\student_a.json"), "results/mlp/student_a.json")

    def test_legacy_absolute_paths_map_into_this_repo(self):
        for p in ("C:\\Users\\example\\liftmind_lab\\results\\mlp\\student_a.json",  # 과거 기록 형식
                  "D:\\other\\clone\\results\\mlp\\student_a.json",                  # 다른 사용자·위치
                  "/home/pi/liftmind/results/mlp/student_a.json"):                   # POSIX
            self.assertEqual(resolve_result_path(p), self.expect("mlp", "student_a.json"), p)

    def test_recorded_selection_paths_unchanged_behavior(self):
        """기록된 selection.json 경로는 저장소 기준 상대 경로이고, 존재하는 결과 파일로 해석된다."""
        for sel_rel in (("mlp", "selection.json"), ("mlp_v2", "selection.json")):
            with open(os.path.join(REPO_ROOT, "results", *sel_rel), encoding="utf-8") as f:
                sel = json.load(f)
            for v in sel["variants"].values():
                self.assertTrue(v["path"].startswith("results/"), v["path"])   # 개인 절대 경로 재기록 방지
                got = resolve_result_path(v["path"])
                self.assertTrue(os.path.isfile(got), got)
                if os.path.exists(v["path"]):
                    self.assertEqual(got, os.path.realpath(v["path"]))

    def test_rejects_unsafe_or_foreign_paths(self):
        bad = ["", "results", "results/", "results//x.json", "results/./x.json", "results/../lmsim/mlp.py",
               "../results/mlp/student_a.json", "lmsim/mlp.py", "student_a.json", "/etc/passwd",
               "C:\\Windows\\system32\\drivers\\etc\\hosts", "C:\\x\\results\\..\\..\\secret.json",
               "\\\\server\\share\\results\\..\\x.json", "results/mlp/../../..", None]
        for p in bad:
            with self.assertRaises(ValueError, msg=repr(p)):
                resolve_result_path(p)


@unittest.skipIf(np is None, "numpy not installed")
class TestMLP(unittest.TestCase):
    def test_learns_and_roundtrips(self):
        rs = np.random.RandomState(0)
        X = rs.randn(2000, 5)
        t = (X[:, 0] - 0.5 * X[:, 1] > 0).astype(float)
        m = MLP((5, 32, 16, 1), seed=1)
        m.fit(X, t, epochs=20)
        acc = ((m.proba(X) >= 0.5) == (t >= 0.5)).mean()
        self.assertGreater(acc, 0.95)
        path = os.path.join(tempfile.mkdtemp(), "m.json")
        m.save(path)
        m2 = MLP.load(path)
        self.assertTrue(np.allclose(m.proba(X[:50]), m2.proba(X[:50])))


if __name__ == "__main__":
    unittest.main()
