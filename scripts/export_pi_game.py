"""대결 게임 -> Raspberry Pi 묶음. dist/liftmind_pi_game/ 및 .zip (기존 추론 검사 묶음과 별개).

  .venv\\Scripts\\python.exe scripts\\export_pi_game.py
"""
from __future__ import annotations

import ast
import json
import os
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lmsim.mlp import resolve_result_path, to_result_relpath  # noqa: E402

NAME = "liftmind_pi_game"
OUT = os.path.join(ROOT, "dist", NAME)
LMSIM = ("__init__", "config", "motion", "observation", "policies", "scenario", "sim", "validate",
         "student_features", "mlp", "rollout")
DEMO = ("ai", "dispatch_game", "game", "hardware", "match", "oled", "panel", "record", "rounds")
WEB = ("index.html", "style.css", "themes.css", "art.js", "places.js", "app.js", "fonts/Jua-Regular.ttf", "fonts/OFL.txt")


def main():
    selection = "results/mlp_v2/selection.json"
    with open(os.path.join(ROOT, selection), encoding="utf-8") as f:
        sel = json.load(f)
    model = to_result_relpath(resolve_result_path(sel["variants"][sel["selected"]]["path"]))
    files = {"lmsim/%s.py" % m: "lmsim/%s.py" % m for m in LMSIM}
    files.update({"demo/%s.py" % m: "demo/%s.py" % m for m in DEMO})
    files.update({"demo/web/" + w: "demo/web/" + w for w in WEB})
    files.update({selection: selection, model: model, "deploy/bench_on_pi.py": "bench_on_pi.py",
                  "deploy/README_GAME.md": "README_GAME.md", "deploy/WIRING.md": "WIRING.md",
                  "deploy/wiring.png": "wiring.png", "deploy/hw_test.py": "hw_test.py", "deploy/start.sh": "start.sh"})
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    for src, dst in files.items():
        if src.endswith(".py"):
            with open(os.path.join(ROOT, src), encoding="utf-8") as f:
                ast.parse(f.read(), filename=src, feature_version=(3, 7))      # Pi의 Python 3.7 문법
        target = os.path.join(OUT, dst)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, src), target)
    with zipfile.ZipFile(OUT + ".zip", "w", zipfile.ZIP_DEFLATED) as z:
        for dst in sorted(files.values()):
            z.write(os.path.join(OUT, dst), NAME + "/" + dst)
    print("%d files -> %s.zip (%.1f MB)" % (len(files), OUT, os.path.getsize(OUT + ".zip") / 1e6))


if __name__ == "__main__":
    main()
