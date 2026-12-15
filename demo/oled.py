"""작은 OLED 화면(128x64, SSD1306 계열)에 AI의 선택을 크게 보여준다.

Pi 설정(I2C 켜기)이나 추가 설치 없이 쓰려고, GPIO 두 개로 I2C 신호를 직접 만든다.
화면이 없거나 선이 빠지면 조용히 기다리다가 다시 연결되면 이어서 그린다.
"""
from __future__ import annotations

import threading
import time

W, H = 128, 64
ADDRESSES = (0x3C, 0x3D)
HALF_S = 2e-6       # 신호 한 칸을 유지하는 시간. 규격은 400kHz 이하인데 Pi 4는 쉬지 않으면 더 빠르다
TRIES = 5           # 이만큼 연달아 실패해야 선이 빠진 것으로 본다
RETRY_S = 3.0      # 다시 찾거나 전체를 새로 그리는 간격
# 페이지 주소 방식이라 SH1106 화면에서도 나온다 (옆으로 2칸 밀리므로 가장자리는 비워 둔다)
INIT = (0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40, 0x8D, 0x14, 0x20, 0x02, 0xA1, 0xC8, 0xDA, 0x12,
        0x81, 0xCF, 0xD9, 0xF1, 0xDB, 0x40, 0xA4, 0xA6)
# 5x7 글자. 한 줄이 왼쪽부터 세로 한 칸이고 아래 비트가 위쪽 점이다
FONT = {
    " ": "0000000000", "0": "3e5149453e", "1": "00427f4000", "2": "4261514946", "3": "2141454b31",
    "4": "1814127f10", "5": "2745454539", "6": "3c4a494930", "7": "0171090503", "8": "3649494936",
    "9": "064949291e", "A": "7e1111117e", "B": "7f49494936", "C": "3e41414122", "D": "7f4141221c",
    "E": "7f49494941", "F": "7f09090901", "G": "3e4149497a", "H": "7f0808087f", "I": "00417f4100", "K": "7f08142241",
    "L": "7f40404040", "M": "7f020c027f", "N": "7f0408107f", "O": "3e4141413e", "P": "7f09090906", "R": "7f09192946",
    "S": "4649494931", "T": "01017f0101", "U": "3f4040403f", "V": "1f2040201f", "Y": "0708700807",
    "/": "2010080402", "-": "0808080808", ".": "0060600000", "^": "04067f0604", "v": "10307f3010"}


class Canvas:
    def __init__(self):
        self.pages = [bytearray(W) for _ in range(H // 8)]

    def text(self, x, y, text, size=1):
        for char in text:
            for i, bits in enumerate(bytes.fromhex(FONT[char])):
                for j in range(7):
                    if bits >> j & 1:
                        self.fill(x + i * size, y + j * size, size, size)
            x += 6 * size

    def fill(self, x, y, w, h):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.pages[yy // 8][xx] ^= 1 << yy % 8


def view(snapshot):
    """화면 값에서 OLED에 쓸 것만 뽑는다. 이 값이 바뀔 때만 다시 그린다."""
    p, m = snapshot.get("panel"), snapshot.get("match")
    if snapshot["state"] == "panel" and p:
        sent = p["sent"]
        return ("panel", p["floor"], p["dir"], p["load"], p["capacity"], "AB"[p["car"] if sent is None else sent],
                "AI PICK" if sent is None else "HERE" if p["arrived"] else "GO")
    if snapshot["state"] in ("play", "result") and m:
        return ("match", "%.1f" % m["me"]["score"], "%.1f" % m["ai"]["score"])
    return ("idle",)


def draw(shown):
    """view() -> 8줄(각 128바이트). 배차기에서는 AI가 고른 차를 크게 보여준다."""
    c = Canvas()
    if shown[0] == "panel":
        _, floor, direction, load, capacity, car, word = shown
        c.text(6, 6, "%dF %s" % (floor, "^" if direction > 0 else "v"), 2)
        c.text(6, 29, "A LOAD %d/%d" % (load, capacity))
        c.text(6, 46, word, 1 if word == "AI PICK" else 2)
        if word != "AI PICK":              # 보낸 뒤에는 흰 바탕에 검은 글자
            c.fill(80, 2, 44, 60)
        c.text(87, 11, car, 6)
    elif shown[0] == "match":
        c.text(6, 8, "YOU " + shown[1], 2)
        c.text(6, 38, "AI  " + shown[2], 2)
    else:
        c.text(16, 14, "LIFTMIND", 2)
        c.text(28, 42, "ON-DEVICE AI")
    return [bytes(page) for page in c.pages]


class Bus:
    """GPIO 두 개로 만든 I2C 쓰기 전용 신호. 상대가 응답(ACK)하지 않으면 OSError."""

    def __init__(self, sda, scl, gpio=None):
        if gpio is None:
            import RPi.GPIO as gpio
        self.io, self.sda, self.scl = gpio, sda, scl
        gpio.setwarnings(False)
        gpio.setmode(gpio.BCM)
        gpio.setup(sda, gpio.OUT, initial=1)
        gpio.setup(scl, gpio.OUT, initial=1)

    def write(self, address, data):
        sda, scl = self.sda, self.scl

        def out(pin, value):
            self.io.output(pin, value)
            self.hold()

        out(sda, 1); out(scl, 1); out(sda, 0); out(scl, 0)          # 시작
        try:
            for byte in (address << 1,) + tuple(data):
                for shift in range(7, -1, -1):
                    out(sda, byte >> shift & 1); out(scl, 1); out(scl, 0)
                self.io.setup(sda, self.io.IN)                      # 상대가 응답할 차례
                out(scl, 1)
                silent = self.io.input(sda)
                out(scl, 0)
                self.io.setup(sda, self.io.OUT, initial=0)
                if silent:
                    raise OSError("OLED 응답 없음")
        finally:
            out(sda, 0); out(scl, 1); out(sda, 1)                   # 끝

    @staticmethod
    def hold():
        end = time.perf_counter() + HALF_S
        while time.perf_counter() < end:
            pass

    def close(self):
        self.io.cleanup((self.sda, self.scl))


class Oled:
    def __init__(self, sda, scl, bus=None):
        self.bus = bus or Bus(sda, scl)
        self.address, self.sent = None, {}
        self.wanted = ("idle",)
        self.wake, self.stopping = threading.Event(), False
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    @property
    def connected(self):
        return self.address is not None

    def show(self, snapshot):
        """그릴 값만 바꿔 놓고 바로 돌아온다. 느린 전송은 다른 스레드가 한다."""
        shown = view(snapshot)
        if shown != self.wanted:
            self.wanted = shown
            self.wake.set()

    def refresh(self, again):
        """바뀐 줄만 보낸다. again이면 설정과 전체 그림을 다시 보낸다 (선이 빠졌다 꽂힌 경우)."""
        if self.address is None:
            self.address = self._find()
            again = True
        if again:
            self._send((0x00,) + INIT)
            self.sent = {}
        for i, page in enumerate(draw(self.wanted)):
            if page != self.sent.get(i):
                self._send((0x00, 0xB0 + i, 0x00, 0x10), (0x40,) + tuple(page))
                self.sent[i] = page
        if again:
            self._send((0x00, 0xAF))                        # 첫 그림을 다 보낸 뒤 켠다

    def _send(self, *messages):
        """잡음으로 한 번 실패하면 처음부터 다시 보낸다 (줄 위치와 그림은 한 묶음이라 같이 보낸다)."""
        for left in range(TRIES - 1, -1, -1):
            try:
                for message in messages:
                    self.bus.write(self.address, message)
                return
            except OSError:
                if not left:
                    raise

    def _find(self):
        for address in ADDRESSES * TRIES:
            try:
                self.bus.write(address, (0x00, 0xE3))       # 아무 일도 안 하는 명령
                return address
            except OSError:
                pass
        raise OSError("OLED 없음")

    def _run(self):
        changed = True
        while not self.stopping:
            try:
                self.refresh(again=not changed)
            except OSError:
                self.address = None
            changed = self.wake.wait(RETRY_S)
            self.wake.clear()

    def close(self):
        self.stopping = True
        self.wake.set()
        self.thread.join(5.0)
        try:
            if self.address is not None:
                self.bus.write(self.address, (0x00, 0xAE))         # 화면 끄기
        except OSError:
            pass
        self.bus.close()
