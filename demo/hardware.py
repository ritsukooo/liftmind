"""Raspberry Pi 버튼, 센서, 작은 화면, LED (모두 선택 사항). 배선은 deploy/WIRING.md.

부품마다 따로 켠다. 하나가 없거나 고장 나도 나머지와 키보드는 계속 쓸 수 있다.
핀은 BCM 번호다. 전원은 모두 3.3V이고, 버튼은 핀과 GND 사이에 연결한다 (내부 풀업).
"""
from __future__ import annotations

import time
import warnings
from queue import Empty, Queue

from demo.oled import Oled

BUTTON_PINS = {"a": 5, "b": 6, "start": 13, "hint": 19}   # 보드 핀 29, 31, 33, 35
LED_PINS = (20, 21)                                       # A 38, B 40
SONAR_PINS = {"trigger": 23, "echo": 24}                  # 16, 18
LIGHT_PINS = {"power": 26, "sense": 16}                   # 37, 36 (3.3V 핀이 모자라 26번을 켜서 전원으로 쓴다)
OLED_PINS = {"sda": 2, "scl": 3}                          # 3, 5
HOLD_S = 1.5                  # 준비 버튼을 이만큼 누르고 있으면 첫 화면
NEAR_M, FAR_M = 0.35, 0.5     # 이보다 가까우면 사람이 왔고, 이보다 멀면 떠났다
MIN_M = 0.02                  # 센서가 잴 수 있는 가장 가까운 거리. 더 작은 값은 잘못 읽은 것이다


class Presence:
    """거리 -> 사람이 와서 멈춘 순간 한 번만 True. 떠났다가 다시 와야 또 부른다."""
    ARRIVE_S, LEAVE_S = 0.3, 0.5

    def __init__(self):
        self.here, self.since = False, None

    def update(self, metres, now):
        moving = metres is not None and (metres > FAR_M if self.here else metres < NEAR_M)
        if not moving:
            self.since = None
            return False
        if self.since is None:
            self.since = now
        if now - self.since < (self.LEAVE_S if self.here else self.ARRIVE_S):
            return False
        self.here, self.since = not self.here, None
        return self.here


class LightGate:
    """문 앞 빛이 잠깐 가려졌다가 돌아오면 한 명이 지나간 것으로 센다. 방이 어두워진 것은 세지 않는다."""
    MIN_S, MAX_S, STEADY_S = 0.08, 2.0, 0.4

    def __init__(self):
        self.lit, self.since, self.was_steady = None, 0.0, False

    def update(self, lit, now):
        if lit == self.lit:
            return False
        lasted, steady = now - self.since, self.was_steady
        first, self.lit, self.since = self.lit is None, lit, now
        if not lit:                   # 가려지기 전에 충분히 밝았는지 (깜빡임 거르기)
            self.was_steady = not first and lasted >= self.STEADY_S
            return False
        return not first and steady and self.MIN_S <= lasted <= self.MAX_S


def _sonar(gz):
    class Sonar(gz.DistanceSensor):
        """응답이 없으면 '멀다'로 본다. 원래 동작은 마지막 값을 계속 들고 있어 사람이 떠난 것을 놓칠 수 있다."""
        seen = False

        def _read(self):
            try:
                value = super()._read()
            except AttributeError:         # 끄는 중에 gpiozero가 핀을 먼저 닫은 경우
                return 1.0
            if value is None or value < MIN_M:      # 최대 거리가 1m라 값이 곧 m다
                return 1.0
            Sonar.seen = True
            return value
    warnings.filterwarnings("ignore", message="no echo received")
    warnings.filterwarnings("ignore", message="echo pin set high")
    return Sonar(echo=SONAR_PINS["echo"], trigger=SONAR_PINS["trigger"], queue_len=5, max_distance=1, partial=True)


class Hardware:
    def __init__(self, gz=None, oled=None, clock=time.monotonic):
        self.events, self.clock = Queue(), clock   # 버튼 콜백은 다른 스레드에서 오므로 큐로 넘긴다
        self.buttons, self.leds, self.errors = {}, [], {}
        self.sonar = self.light = self.light_power = self.oled = None
        self.metres, self.lit = None, None
        self.presence, self.gate = Presence(), LightGate()
        if gz is None:
            try:
                import gpiozero as gz
            except Exception as exc:
                self._failed("gpiozero", exc)
        if gz is not None:
            for part in (self._open_buttons, self._open_leds, self._open_sonar, self._open_light):
                try:
                    part(gz)
                except Exception as exc:       # 부품 하나의 문제로 시연이 멈추지 않게 한다
                    self._failed(part.__name__[6:], exc)
        try:
            self.oled = Oled(OLED_PINS["sda"], OLED_PINS["scl"]) if oled is None else oled
        except Exception as exc:
            self._failed("oled", exc)

    def _failed(self, part, exc):
        self.errors[part] = "%s: %s" % (type(exc).__name__, exc)

    def _open_buttons(self, gz):
        for name, pin in BUTTON_PINS.items():
            button = gz.Button(pin, pull_up=True, bounce_time=0.05, hold_time=HOLD_S)
            button.when_pressed = lambda name=name: self.events.put(name)
            self.buttons[name] = button
        # 키보드가 없을 때 첫 화면으로 돌아가는 방법
        self.buttons["start"].when_held = lambda: self.events.put("leave")
        # 힌트 버튼이 없을 때 배차기의 다른 상황 (게임에서는 무시한다)
        self.buttons["b"].when_held = lambda: self.events.put("b_hold")

    def _open_leds(self, gz):
        self.leds = [gz.LED(pin) for pin in LED_PINS]

    def _open_sonar(self, gz):
        self.sonar = _sonar(gz)

    def _open_light(self, gz):
        self.light_power = gz.LED(LIGHT_PINS["power"])
        self.light_power.on()
        self.light = gz.Button(LIGHT_PINS["sense"], pull_up=False)      # 밝으면 눌림

    def pressed(self):
        names = []
        while True:
            try:
                names.append(self.events.get_nowait())
            except Empty:
                return names

    def sensed(self):
        """센서를 읽고 방금 일어난 일을 돌려준다: person (앞에 사람이 왔다), rider (한 명이 문을 지나갔다)."""
        out = []
        for part, read in (("sonar", self._read_sonar), ("light", self._read_light)):
            if getattr(self, part) is None:
                continue
            try:
                out += read(self.clock())
            except Exception as exc:           # 시연 중에 센서가 고장 나면 그 센서만 끈다
                self._failed(part, exc)
                setattr(self, part, None)
        return out

    def _read_sonar(self, now):
        self.metres = self.sonar.distance if self.sonar.seen else None
        return ["person"] if self.presence.update(self.metres, now) else []

    def _read_light(self, now):
        self.lit = self.light.is_pressed
        return ["rider"] if self.gate.update(self.lit, now) else []

    def readings(self):
        """화면에 보여줄 센서 값. 초음파가 한 번도 응답하지 않았으면 None."""
        return {"cm": None if self.metres is None else int(round(self.metres * 100)), "here": self.presence.here}

    def show(self, states, snapshot=None):
        for led, on in zip(self.leds, states):
            led.on() if on else led.off()
        if self.oled is not None and snapshot is not None:
            self.oled.show(snapshot)

    def close(self):
        for device in list(self.buttons.values()) + self.leds + [self.sonar, self.light, self.light_power, self.oled]:
            if device is not None:
                device.close()
        self.buttons, self.leds = {}, []
        self.sonar = self.light = self.light_power = self.oled = None
