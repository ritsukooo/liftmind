"""Raspberry Pi 버튼과 LED (선택 사항). gpiozero가 없거나 연결에 실패하면 키보드만 쓴다.

배선 (BCM 번호 / 괄호는 보드 핀 번호). 버튼은 핀과 GND 사이에 연결한다 (내부 풀업 사용, 외부 전압 금지).
LED는 핀 -> 저항(220~330옴) -> LED 긴 다리, 짧은 다리 -> GND.
I2C(2, 3)와 흔한 SPI LCD가 쓰는 핀(7~11, 17, 18, 24, 25)은 피했다.
"""
from __future__ import annotations

from queue import Empty, Queue

BUTTON_PINS = {"a": 5, "b": 6, "start": 13, "hint": 19}   # (29) (31) (33) (35)
LED_PINS = (20, 21)                                       # A (38), B (40)


class Hardware:
    def __init__(self, button_cls=None, led_cls=None):
        self.events = Queue()      # 버튼 콜백은 다른 스레드에서 오므로 큐로 화면에 넘긴다
        self.buttons, self.leds, self.error = [], [], None
        try:
            if button_cls is None:
                from gpiozero import LED, Button
                button_cls, led_cls = Button, LED
            for name, pin in BUTTON_PINS.items():
                button = button_cls(pin, pull_up=True, bounce_time=0.05)
                button.when_pressed = lambda name=name: self.events.put(name)
                self.buttons.append(button)
            self.leds = [led_cls(pin) for pin in LED_PINS]
        except Exception as exc:       # 부품·라이브러리 문제로 시연이 멈추지 않게 한다
            self.error = "%s: %s" % (type(exc).__name__, exc)
            self.close()

    def pressed(self):
        names = []
        while True:
            try:
                names.append(self.events.get_nowait())
            except Empty:
                return names

    def show(self, states):
        for led, on in zip(self.leds, states):
            led.on() if on else led.off()

    def close(self):
        for device in self.buttons + self.leds:
            device.close()
        self.buttons, self.leds = [], []
