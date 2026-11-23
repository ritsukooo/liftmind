"""Pi 배포 파일의 Python 3.7 / NumPy 1.16 호환성 정적 점검 (PC에서 실행, 실제 3.7 실행을 대신하지는 못함).

1. ast.parse(feature_version=(3, 7))로 3.8+ 문법(:=, 위치 전용 인자 등) 검출
2. 3.8+ 표준 라이브러리 API 사용 검출 (statistics.fmean, math.dist, math.prod 등)
3. NumPy 사용 API를 1.16에 있는 목록과 대조, np.load는 allow_pickle=False 필수
4. 평가되는 위치의 PEP 585/604 표기(list[int], X | None) 검출: from __future__ import annotations 없이 쓰면 3.7에서 오류
"""
from __future__ import annotations

import ast
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = [os.path.join(ROOT, "deploy", f) for f in ("liftmind_infer.py", "check_on_pi.py")] + \
        [os.path.join(ROOT, "lmsim", f) for f in ("__init__.py", "config.py", "motion.py", "observation.py",
                                                    "policies.py", "scenario.py", "sim.py", "validate.py",
                                                    "student_features.py")]
PY38_API = ("statistics.fmean", "statistics.geometric_mean", "math.dist", "math.prod", "math.isqrt",
            "math.comb", "math.perm", "functools.cached_property", "functools.cache", "removeprefix",
            "removesuffix", "zoneinfo", "graphlib", "typing.Literal", "typing.Final", "typing.Protocol",
            "TypedDict", "shlex.join", "itertools.pairwise", "bisect.insort(key", "dataclass(slots",
            "dataclass(kw_only")      # match 문은 ast feature_version 검사가 잡는다
NP_ALLOWED = {"load", "asarray", "array", "dot", "maximum", "exp", "clip", "where", "abs", "max", "sum",
              "all", "float64", "__version__"}


def main():
    problems = []
    for path in FILES:
        src = open(path, encoding="utf-8").read()
        rel = os.path.relpath(path, ROOT)
        try:
            ast.parse(src, filename=rel, feature_version=(3, 7))
        except SyntaxError as e:
            problems.append(f"{rel}: 3.7 syntax error: {e}")
        for api in PY38_API:
            if api in src:
                problems.append(f"{rel}: uses {api!r}")
        future = "from __future__ import annotations" in src
        if not future and re.search(r":\s*(list|dict|tuple|set)\[|->\s*(list|dict|tuple|set)\[|\w \| None", src):
            problems.append(f"{rel}: PEP 585/604 annotations without __future__ import")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "np":
                if node.attr not in NP_ALLOWED:
                    problems.append(f"{rel}: numpy API np.{node.attr} not in 1.16-checked list")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and \
                    isinstance(node.func.value, ast.Name) and node.func.value.id == "np" and node.func.attr == "load":
                kw = {k.arg: k.value for k in node.keywords}
                if not (isinstance(kw.get("allow_pickle"), ast.Constant) and kw["allow_pickle"].value is False):
                    problems.append(f"{rel}: np.load without allow_pickle=False")
    print(f"checked {len(FILES)} files")
    for p in problems:
        print("  PROBLEM:", p)
    print("RESULT:", "PASS" if not problems else "FAIL")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
