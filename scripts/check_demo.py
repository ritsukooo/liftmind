"""완료 전 검사. 하나라도 실패하면 끝난 것이 아니다.

  .venv\\Scripts\\python.exe scripts\\check_demo.py

1. 전체 테스트 (핀 번호와 배선 안내가 같은지도 여기서 본다)
2. Pi에 들어가는 코드의 Python 3.7 문법과 API
3. 문서의 금지 표현 (CLAUDE.md의 표현 규칙)
4. 커밋하면 안 되는 파일이 git에 들어가지 않았는지
5. Pi 묶음을 새로 만들어, 저장소 밖에서 실제로 켜지고 버튼 입력과 배차기가 되는지
"""
from __future__ import annotations

import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from scripts import check_py37_compat, export_pi_game  # noqa: E402

# (찾을 표현, 이유). '말하면 안 된다'고 적은 줄은 NOT으로 거른다
BANNED = ((r"선생님은 느려서|교사는 느려서|교사 AI는 느려서", "계산이 약 260배 무겁다고 쓴다"),
          (r"Pi에서(도)? (약 )?260배", "260배는 PC 기준이다"),
          (r"목표(를|에) 달성", "목표 8%에 미달했다"),
          (r"(아파트|네 건물|4개 건물)에서(도)? (검증|시험|실험)(했|됐)", "교통은 사무실형 하나다"))
NOT = re.compile(r"않|말하면|안 된다|금지|아니|못|주의|\"|“")
NEVER_COMMIT = re.compile(r"^(data/|CLAUDE\.md$)|(^|/)\.env|\.pem$|id_rsa")


def run(*args):
    done = subprocess.run(args, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return done.returncode, done.stdout.decode("utf-8", "replace")


def tests():
    code, out = run(sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".")
    return [] if code == 0 else [out[-3000:]]


def old_python():
    problems = []
    for name in ["demo/%s.py" % m for m in export_pi_game.DEMO] + ["deploy/hw_test.py", "deploy/bench_on_pi.py"]:
        with open(os.path.join(ROOT, name), encoding="utf-8") as f:
            source = f.read()
        problems += ["%s: %s은 Python 3.8 이상" % (name, api) for api in check_py37_compat.PY38_API
                     if api in source and 'hasattr(%s, "%s")' % tuple(api.split(".")[:2] if "." in api else ("", api)) not in source]
    return problems


def words():
    problems = []
    for name in run("git", "ls-files", "-co", "--exclude-standard", "*.md")[1].splitlines():
        if name.startswith("data/"):
            continue
        with open(os.path.join(ROOT, name), encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                problems += ["%s:%d %s (%s)" % (name, n, line.strip()[:80], why) for pattern, why in BANNED
                             if re.search(pattern, line) and not NOT.search(line)]
    return problems


def tracked():
    return ["git에 들어가 있음: " + name for name in run("git", "ls-files")[1].splitlines() if NEVER_COMMIT.search(name)]


def bundle():
    export_pi_game.main()
    with tempfile.TemporaryDirectory() as folder:
        with zipfile.ZipFile(export_pi_game.OUT + ".zip") as z:
            z.extractall(folder)
        home = os.path.join(folder, export_pi_game.NAME)
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        game = subprocess.Popen([sys.executable, "-m", "demo.dispatch_game", "--no-browser", "--gpio"], cwd=home, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            port, log = None, ""
            for raw in game.stdout:
                log += raw.decode("utf-8", "replace")
                found = re.search(r"127\.0\.0\.1:(\d+)", log)
                if found:
                    port = int(found.group(1))
                    break
            if port is None:
                return ["묶음이 켜지지 않음: " + log]
            time.sleep(1.2)
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            conn.request("POST", "/press/b", headers={"Content-Type": "application/json"})
            conn.getresponse().read()
            time.sleep(0.5)
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            conn.request("GET", "/events")
            snapshot = json.loads(conn.getresponse().readline().decode()[6:])
            conn.close()
            return [] if snapshot["state"] == "panel" and snapshot["panel"]["p"] > 0.5 else ["배차기가 열리지 않음"]
        finally:
            game.terminate()
            game.wait(10)
            game.stdout.close()


def main():
    failed = 0
    for name, check in (("테스트", tests), ("Python 3.7", old_python), ("금지 표현", words), ("커밋 금지 파일", tracked),
                        ("Pi 묶음 실행", bundle)):
        problems = check()
        failed += bool(problems)
        print("[%s] %s" % ("실패" if problems else "통과", name), flush=True)
        for problem in problems:
            print("   ", problem)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
