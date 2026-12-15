"""부품 코드: 버튼, 센서 판정, OLED 신호. 실제 부품 없이 가짜 장치로 확인한다."""
import os
import re
import time
import unittest

from demo import hardware
from demo.hardware import Hardware, LightGate, Presence
from demo.oled import ADDRESSES, Bus, Oled, draw, view

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARD = {2: 3, 3: 5, 5: 29, 6: 31, 13: 33, 16: 36, 19: 35, 20: 38, 21: 40, 23: 16, 24: 18, 26: 37}     # BCM -> 보드 핀
PANEL = {"state": "panel", "panel": {"floor": 9, "dir": -1, "load": 6, "capacity": 8, "car": 1, "sent": None,
                                     "arrived": False}}


class Device:
    broken = ()

    def __init__(self, pin=None, **kw):
        if pin in self.broken:
            raise RuntimeError("no pin %s" % pin)
        self.pin, self.kw, self.lit, self.is_pressed, self.closed = pin, kw, False, False, False

    def on(self):
        self.lit = True

    def off(self):
        self.lit = False

    def close(self):
        self.closed = True


class FakeSonar(Device):
    echo = None

    def __init__(self, **kw):
        super().__init__(**kw)

    def _read(self):
        return self.echo

    @property
    def distance(self):
        return self._read()


def fake_gz(broken=()):
    class Part(Device):
        pass
    Part.broken = broken

    class gz:
        Button = LED = Part
        DistanceSensor = type("DistanceSensor", (FakeSonar,), {})
    return gz


class FakeOled:
    connected, shown = True, None

    def show(self, snapshot):
        self.shown = snapshot

    def close(self):
        pass


class FakeScreen:
    """RPi.GPIO 자리에 넣는 가짜 SSD1306. 핀이 움직이는 대로 I2C 신호를 읽어 화면 메모리를 채운다."""
    BCM, OUT, IN = "bcm", "out", "in"

    def __init__(self, address=0x3C):
        self.address, self.plugged = address, True
        self.level = {}
        self.ram = [bytearray(128) for _ in range(8)]
        self.page = self.col = 0
        self.on, self.ack, self.bits, self.message = False, False, None, []
        self.noise = self.asked = 0              # noise: 응답을 이만큼에 한 번 놓친다

    def setwarnings(self, on):
        pass

    def setmode(self, mode):
        pass

    def setup(self, pin, mode, initial=None):
        if mode == self.IN:
            self.sda_in = True
        else:
            self.sda_in = False
            if initial is not None:
                self.output(pin, initial)

    def input(self, pin):
        self.asked += 1
        if self.noise and self.asked % self.noise == 0:
            return 1
        return 0 if self.ack and self.plugged else 1

    def cleanup(self, pins):
        pass

    def output(self, pin, value):
        old, self.level[pin] = self.level.get(pin, 1), value
        sda, scl = 2, 3
        if pin == sda and self.level.get(scl) == 1 and old != value:
            if value == 0:                       # 시작
                self.bits, self.message = [], []
            else:                                # 끝
                self.run(self.message)
                self.bits = None
        elif pin == scl and value == 1 and old == 0 and self.bits is not None:
            if len(self.bits) == 8:              # 9번째 클록은 응답 자리
                self.bits = []
            else:
                self.bits.append(self.level[sda])
                if len(self.bits) == 8:
                    byte = int("".join(map(str, self.bits)), 2)
                    if not self.message:
                        self.ack = byte == self.address << 1
                    self.message.append(byte)

    def run(self, message):
        if len(message) < 2 or message[0] != self.address << 1 or not self.plugged:
            return
        control, data = message[1], message[2:]
        if control == 0x40:
            for byte in data:
                self.ram[self.page][self.col] = byte
                self.col = (self.col + 1) % 128
        elif data and 0xB0 <= data[0] <= 0xB7:
            self.page, self.col = data[0] - 0xB0, (data[2] & 15) << 4 | data[1] & 15
        elif data in ([0xAF], [0xAE]):
            self.on = data == [0xAF]


class TestSensors(unittest.TestCase):
    def feed(self, sensor, values, step=0.05):
        """값을 순서대로 넣고, 감지된 순간의 번호를 돌려준다."""
        return [i for i, v in enumerate(values) if sensor.update(v, i * step)]

    def test_person_is_reported_once_per_visit(self):
        far, near = [1.0] * 20, [0.2] * 60
        self.assertEqual(len(self.feed(Presence(), far + near)), 1)            # 서 있는 동안은 한 번만
        self.assertEqual(len(self.feed(Presence(), near + far + near)), 2)     # 떠났다가 다시 오면 또
        self.assertEqual(self.feed(Presence(), far + [0.2] * 3 + far), [])     # 잠깐 스친 것은 무시
        self.assertEqual(self.feed(Presence(), [None] * 50), [])               # 센서가 없으면 조용히
        self.assertEqual(len(self.feed(Presence(), near + [0.4] * 30 + near)), 1)   # 경계에서 흔들려도 한 번

    def test_light_gate_counts_people_passing(self):
        lit, dark = [True] * 20, [False] * 6
        self.assertEqual(len(self.feed(LightGate(), lit + dark + lit + dark + lit)), 2)
        self.assertEqual(self.feed(LightGate(), [False] * 100), [])             # 선이 없으면 계속 어두움
        self.assertEqual(self.feed(LightGate(), lit + [False] * 100 + lit), []) # 방이 어두워진 것은 세지 않는다
        self.assertEqual(self.feed(LightGate(), [False] * 10 + lit), [])
        self.assertEqual(self.feed(LightGate(), lit + [False, True] * 20), [])  # 깜빡임은 세지 않는다


class TestHardware(unittest.TestCase):
    def open(self, broken=()):
        self.now = 0.0
        return Hardware(fake_gz(broken), FakeOled(), clock=lambda: self.now)

    def test_buttons_and_leds(self):
        hw = self.open()
        self.assertEqual(hw.errors, {})
        for button in hw.buttons.values():
            button.when_pressed()
        hw.buttons["start"].when_held()
        hw.buttons["b"].when_held()
        self.assertEqual(hw.pressed(), ["a", "b", "start", "hint", "leave", "b_hold"])
        self.assertEqual(hw.pressed(), [])
        hw.show([True, False], PANEL)
        self.assertEqual([led.lit for led in hw.leds], [True, False])
        self.assertIs(hw.oled.shown, PANEL)
        hw.close()

    def test_sensors(self):
        hw = self.open()
        self.assertTrue(hw.light_power.lit)
        hw.sensed()
        self.assertIsNone(hw.readings()["cm"])          # 한 번도 응답이 없으면 화면에 쓰지 않는다
        type(hw.sonar).echo = 0.2
        hw.sonar._read()
        got = []
        for i in range(40):
            self.now = i * 0.05
            hw.light.is_pressed = not 20 <= i < 25
            got += hw.sensed()
        self.assertEqual(sorted(got), ["person", "rider"])
        self.assertEqual(hw.readings(), {"cm": 20, "here": True})
        type(hw.sonar).echo = None                      # 응답이 끊기면 멀어진 것으로 본다
        self.assertEqual(hw.sonar._read(), 1.0)
        type(hw.sonar).echo = 0.0                       # 잘못 읽은 0을 사람으로 착각하지 않는다
        self.assertEqual(hw.sonar._read(), 1.0)

    def test_one_broken_part_does_not_stop_the_rest(self):
        hw = self.open(broken=(hardware.LED_PINS[0], hardware.LIGHT_PINS["sense"]))
        self.assertEqual(sorted(hw.errors), ["leds", "light"])
        self.assertEqual(sorted(hw.buttons), ["a", "b", "hint", "start"])
        hw.sensed()
        hw.show([True, True], PANEL)

        def fail():
            raise OSError("gone")
        hw.sonar.seen = True
        type(hw.sonar).distance = property(lambda self: fail())
        self.assertEqual(hw.sensed(), [])
        self.assertIsNone(hw.sonar)
        self.assertEqual(hw.sensed(), [])
        hw.close()

    def test_works_without_any_library(self):
        hw = Hardware()             # PC에는 gpiozero도 RPi.GPIO도 없다
        self.assertEqual((hw.pressed(), hw.sensed()), ([], []))
        hw.show([True, True], PANEL)
        hw.close()

    def test_wiring_guide_matches_the_code(self):
        pins = list(hardware.BUTTON_PINS.values()) + list(hardware.LED_PINS) + [
            p for group in (hardware.SONAR_PINS, hardware.LIGHT_PINS, hardware.OLED_PINS) for p in group.values()]
        self.assertEqual(len(pins), len(set(pins)))
        with open(os.path.join(ROOT, "deploy", "WIRING.md"), encoding="utf-8") as f:
            rows = re.findall(r"\*\*(\d+)번\*\* \(GPIO (\d+)\)", f.read())
        self.assertEqual({int(bcm): int(board) for board, bcm in rows}, {p: BOARD[p] for p in pins})


class TestOled(unittest.TestCase):
    def wait(self, check):
        end = time.time() + 5
        while not check():
            self.assertLess(time.time(), end)
            time.sleep(0.01)

    def screen(self, address):
        gpio = FakeScreen(address)
        oled = Oled(2, 3, Bus(2, 3, gpio))
        self.addCleanup(oled.close)
        return gpio, oled

    def test_picture_arrives_over_the_wires(self):
        for address in ADDRESSES:
            gpio, oled = self.screen(address)
            self.wait(lambda: gpio.on)
            for shown in (PANEL, {"state": "title"}, dict(PANEL, panel=dict(PANEL["panel"], car=0, sent=0))):
                oled.show(shown)
                self.wait(lambda: [bytes(p) for p in gpio.ram] == draw(view(shown)))

    def test_survives_a_loose_wire(self):
        gpio, oled = self.screen(0x3C)
        self.wait(lambda: gpio.on)
        gpio.plugged = False
        oled.show(PANEL)
        self.wait(lambda: not oled.connected)
        gpio.ram, gpio.plugged = [bytearray(128) for _ in range(8)], True
        oled.wake.set()                                 # 다시 찾는 간격을 기다리지 않는다
        self.wait(lambda: [bytes(p) for p in gpio.ram] == draw(view(PANEL)))

    def test_noise_does_not_look_like_a_loose_wire(self):
        gpio, oled = self.screen(0x3C)
        self.wait(lambda: gpio.on)
        gpio.noise = 400                                # 한 화면(약 1100바이트)에 두세 번 실패한다
        seen = []
        for _ in range(10):
            for shown in (PANEL, {"state": "title"}):
                oled.show(shown)
                self.wait(lambda: seen.append(oled.connected) or [bytes(p) for p in gpio.ram] == draw(view(shown)))
        self.assertTrue(all(seen))

    def test_signal_is_not_faster_than_the_screen_allows(self):
        gpio = FakeScreen()
        start = time.perf_counter()
        Bus(2, 3, gpio).write(0x3C, [0x40] + [0] * 128)
        self.assertGreater(time.perf_counter() - start, 130 * 9 * 2.5e-6)

    def test_every_view_fits(self):
        for floor in range(1, 11):
            for load in range(9):
                for word in ("AI PICK", "GO", "HERE"):
                    pages = draw(("panel", floor, 1, load, 8, "AB"[load % 2], word))
                    self.assertEqual([len(p) for p in pages], [128] * 8)
                    self.assertFalse(any(p[0] or p[1] or p[126] or p[127] for p in pages))    # SH1106은 2칸 밀린다
        draw(("match", "99.9", "0.0"))


if __name__ == "__main__":
    unittest.main()
