"""부품 확인: 연결한 부품을 하나씩 눌러보고 값을 본다. 게임을 끄고 실행한다.

  python3 hw_test.py        (끝내기: Ctrl+C)
"""
from __future__ import annotations

import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE if os.path.isdir(os.path.join(HERE, "demo")) else os.path.dirname(HERE))

from demo.hardware import Hardware  # noqa: E402

NAMES = {"a": "버튼 A", "b": "버튼 B", "start": "준비(조이스틱 누르기)", "hint": "힌트 버튼", "leave": "준비 길게 누름",
         "b_hold": "B 길게 누름"}
SENSED = {"person": "초음파: 사람이 왔다!", "rider": "빛 센서: 한 명 지나갔다!"}
FLOORS = {"floor": 9, "dir": -1, "load": 2, "capacity": 8, "car": 0, "sent": None, "arrived": False}


def status(hw):
    cm = hw.readings()["cm"]
    held = [NAMES[name] for name, button in hw.buttons.items() if button.is_pressed]
    return " | ".join(("초음파 " + ("응답 없음" if cm is None else "1m 이상" if cm >= 100 else "%dcm" % cm),
                       "빛 " + ("안 켜짐" if hw.lit is None else "밝음" if hw.lit else "어두움/연결 안 됨"),
                       "OLED " + ("연결됨" if hw.oled is not None and hw.oled.connected else "응답 없음"),
                       "눌림: " + (", ".join(held) or "없음")))


def main():
    hw = Hardware()
    for part, error in hw.errors.items():
        print("%s 켜기 실패: %s" % (part, error))
    print("부품을 하나씩 움직여 보세요. 아무것도 안 눌렀는데 '눌림'이 나오면 버튼을 90도 돌려 꽂으세요.")
    last = 0.0
    try:
        while True:
            for name in hw.pressed():
                print("  ->", NAMES[name])
                if name in ("a", "b"):
                    FLOORS["car"] = "ab".index(name)
            for name in hw.sensed():
                print("  ->", SENSED[name])
            hw.show([FLOORS["car"] == 0, FLOORS["car"] == 1], {"state": "panel", "panel": FLOORS})
            if time.time() - last > 2:
                last = time.time()
                print(status(hw), flush=True)
            time.sleep(1 / 30.0)
    except KeyboardInterrupt:
        pass
    finally:
        hw.close()


if __name__ == "__main__":
    main()
