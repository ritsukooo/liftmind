"""나 vs AI 엘리베이터 대결. 저장소 루트에서 python -m demo.dispatch_game.

이 기기 안에서만 열리는 작은 서버(127.0.0.1)를 켜고 브라우저로 화면을 띄운다. 인터넷은 쓰지 않는다.
  --place apt|office|school|valley   처음에 고를 건물 (게임 안에서도 바꿀 수 있다)
  --kiosk                  전체 화면 (LCD용)
  --gpio                   Raspberry Pi 버튼, 센서, OLED, LED
  --no-browser             서버만 켜기
종료: 첫 화면에서 Esc, 또는 창 닫기, 또는 터미널에서 Ctrl+C.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from demo.ai import load_ai
from demo.game import PLACES, Game
from demo.hardware import Hardware

WEB = Path(__file__).resolve().parent / "web"
FILES = {"/": ("index.html", "text/html; charset=utf-8"),
         "/style.css": ("style.css", "text/css; charset=utf-8"),
         "/themes.css": ("themes.css", "text/css; charset=utf-8"),
         "/art.js": ("art.js", "text/javascript; charset=utf-8"),
         "/places.js": ("places.js", "text/javascript; charset=utf-8"),
         "/app.js": ("app.js", "text/javascript; charset=utf-8"),
         "/fonts/Jua-Regular.ttf": ("fonts/Jua-Regular.ttf", "font/ttf")}
PRESSES = ("a", "b", "start", "hint", "back", "home")
TICK_S = 1 / 30.0
BROWSERS = ("chromium-browser", "chromium", "google-chrome", "chrome", "msedge")
WINDOWS_BROWSERS = (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")


class App:
    """게임을 일정한 간격으로 진행하고 최신 화면 값을 나눠준다."""

    def __init__(self, game, hardware=None):
        self.game, self.hardware = game, hardware
        self.changed = threading.Condition()
        self.data, self.version = json.dumps(game.snapshot()), 0
        self.stopped = threading.Event()
        self.error = None

    def press(self, name):
        with self.changed:
            self.game.press(name)

    def step(self, dt):
        with self.changed:
            if self.hardware is not None:
                for name in self.hardware.pressed():
                    self.game.press(name)
                for name in self.hardware.sensed():
                    self.game.sense(name)
                self.game.sensors = self.hardware.readings()
            self.game.tick(dt)
            snapshot = self.game.snapshot()
            if self.hardware is not None:
                self.hardware.show(self.game.leds(), snapshot)
            self.data = json.dumps(snapshot)
            self.version += 1
            self.changed.notify_all()
            if self.game.quit:
                self.stopped.set()

    def run(self):
        last = time.perf_counter()
        try:
            while not self.stopped.is_set():
                now = time.perf_counter()
                self.step(min(0.1, now - last))
                last = now
                time.sleep(max(0.0, TICK_S - (time.perf_counter() - now)))
        except Exception as exc:
            self.error = exc
            self.stopped.set()

    def wait_newer(self, version):
        with self.changed:
            self.changed.wait_for(lambda: self.version > version or self.stopped.is_set(), timeout=1.0)
            return self.version, self.data


def make_server(app, port=0):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, body=b"", kind="text/plain; charset=utf-8"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path in FILES:
                name, kind = FILES[path]
                self.reply(200, (WEB / name).read_bytes(), kind)
            elif path == "/events":
                self.stream()
            else:
                self.reply(404)

        def stream(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            version = -1
            try:
                while not app.stopped.is_set():
                    version, data = app.wait_newer(version)
                    self.wfile.write(("data: %s\n\n" % data).encode())
                    self.wfile.flush()
            except OSError:
                pass        # 브라우저가 닫힘
            self.close_connection = True

        def do_POST(self):
            # JSON만 받아 다른 웹페이지가 몰래 입력을 보내지 못하게 한다.
            name = self.path[len("/press/"):]
            if self.headers.get("Content-Type") != "application/json":
                self.reply(415)
            elif not self.path.startswith("/press/") or name not in PRESSES:
                self.reply(404)
            else:
                app.press(name)
                self.reply(200, b"ok")

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    return server


def keep_screen_on():
    """시연 중에 화면이 꺼지지 않게 한다. 다시 로그인하거나 재부팅하면 원래대로 돌아간다."""
    if shutil.which("xset") is None:
        return
    for args in (("s", "off"), ("s", "noblank"), ("dpms", "force", "on"), ("-dpms",)):
        try:
            subprocess.call(("xset",) + args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            return


def open_browser(url, kiosk, profile):
    """전용 창을 띄우고 프로세스를 반환한다. 크롬 계열이 없으면 기본 브라우저로 열고 None."""
    exe = next((p for p in map(shutil.which, BROWSERS) if p), None) or \
        next((p for p in WINDOWS_BROWSERS if os.path.exists(p)), None)
    if exe is None:
        webbrowser.open(url)
        return None
    args = [exe, "--app=" + url, "--user-data-dir=" + profile, "--no-first-run", "--no-default-browser-check",
            "--disable-translate", "--disable-features=Translate,TranslateUI", "--lang=ko", "--autoplay-policy=no-user-gesture-required", "--window-size=1040,640"]
    if kiosk:
        args += ["--kiosk", "--start-fullscreen", "--noerrdialogs", "--disable-infobars", "--overscroll-history-navigation=0"]
    return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--place", choices=PLACES, default=PLACES[0])
    parser.add_argument("--kiosk", action="store_true")
    parser.add_argument("--gpio", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    hardware = Hardware() if args.gpio else None
    if hardware is not None:
        for part, error in hardware.errors.items():
            print("%s 없이 진행합니다: %s" % (part, error), flush=True)
    app = App(Game(load_ai(), place=args.place), hardware)
    signal.signal(signal.SIGTERM, lambda *_: app.stopped.set())      # start.sh가 다시 켤 때 브라우저까지 닫고 끝낸다
    server = make_server(app, args.port)
    url = "http://127.0.0.1:%d/" % server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=app.run, daemon=True).start()
    print("게임 주소:", url, flush=True)
    browser, profile = None, tempfile.mkdtemp(prefix="liftmind_")     # 이 게임만 쓰는 브라우저 프로필
    try:
        if args.kiosk:
            keep_screen_on()
        if not args.no_browser:
            browser = open_browser(url, args.kiosk, profile)
        while not app.stopped.wait(0.2):
            if browser is not None and browser.poll() is not None:
                break
    except KeyboardInterrupt:
        pass
    finally:
        app.stopped.set()
        server.shutdown()
        if browser is not None and browser.poll() is None:
            browser.terminate()
            browser.wait(timeout=10)
        if hardware is not None:
            hardware.close()
        shutil.rmtree(profile, ignore_errors=True)
    if app.error is not None:
        raise app.error


if __name__ == "__main__":
    main()
