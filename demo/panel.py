"""AI 배차기: 버튼과 센서 값을 받아 학생 AI가 어느 차를 보낼지 바로 판단한다 (대결이 아니라 장치 시연).

장면마다 차의 위치와 손님, B에 탄 인원은 고정이고, A에 탄 인원만 바꿀 수 있다. 인원이 바뀔 때마다 AI를 다시 돌린다.
장면은 인원에 따라 판단이 바뀌는 것을 보여주려고 골랐다. 대부분의 상황에서는 인원만으로 판단이 바뀌지 않는다.
4~7번 장면은 무작위 장면 2500개 중 판단이 한 번만 바뀌는 것에서 설명하기 쉬운 것을 골랐다 (시연용, 성능 근거 아님).
"""
from __future__ import annotations

import time
from collections import deque

from lmsim import config as C
from lmsim.observation import CarObs, Observation
from lmsim.policies import Nearest

# (이름, A의 층, A 손님이 내릴 층, B의 층, B 손님이 내릴 층, B에 탄 인원, 손님이 부르는 층, 방향)
SCENES = (("A가 내려오는 길", 10, 3, 2, 2, 0, 9, -1),
          ("A가 올라가는 길", 5, 9, 1, 1, 0, 7, 1),
          ("A가 가깝지만 반대로 가는 중", 6, 1, 9, 9, 0, 7, 1),
          ("둘 다 꼭대기에서 내려오는 중", 10, 6, 10, 2, 4, 8, -1),
          ("B가 6명 태우고 올라오는 중", 10, 5, 2, 5, 6, 8, -1),
          ("A는 바로 위, B는 아래에서", 10, 9, 1, 4, 2, 8, -1),
          ("B가 어차피 그 층에 서는 중", 5, 4, 6, 3, 6, 3, -1))
START_LOAD = 2
REFRESH_S = 0.25     # 계산 시간을 계속 보여주려고 판단을 되풀이하는 간격
NET_S = 1.0          # 인터넷 연결을 확인하는 간격
FLOOR_S = 0.45       # 화면에서 한 층 가는 시간
DOOR_S = 0.6
STAY_S = 3.0         # 도착한 뒤 다음 장면으로 돌아가기까지


def device():
    """기기 이름. Raspberry Pi가 아니면 PC."""
    try:
        with open("/proc/device-tree/model", encoding="utf-8") as f:
            return f.read().strip("\0 \n")
    except (OSError, UnicodeDecodeError):
        return "PC"


def online():
    """외부로 나가는 길(기본 경로)이 있는지. 리눅스가 아니면 None. 외부에 접속해 보지는 않는다."""
    try:
        with open("/proc/net/route") as f:
            return any(line.split()[1] == "00000000" for line in f.readlines()[1:])
    except (OSError, IndexError):
        return None


def observation(scene, load):
    """장면을 AI가 받는 입력으로 바꾼다. A에 손님이 있으면 내릴 층으로 움직이는 중이고, 없으면 서 있다."""
    _, floor_a, to_a, floor_b, to_b, load_b, floor, direction = scene
    now = 600.0

    def car(i, at, to, n):
        if n:
            d = 1 if to > at else -1
            return CarObs(i, at, d, "MOVING", n, C.CAPACITY, frozenset((to,)), frozenset(), 0, at + d, now + C.SEG_TIME)
        return CarObs(i, at, 0, "IDLE", 0, C.CAPACITY, frozenset(), frozenset(), 0, None, None)

    return Observation(now, (car(0, floor_a, to_a, load), car(1, floor_b, to_b, load_b)), ((floor, direction, now, -1),),
                       (floor, direction), "general", load + load_b, 300.0)


class Panel:
    def __init__(self, ai):
        self.ai, self.device, self.times = ai, device(), deque(maxlen=41)
        self.count = 0
        self.open(0)

    def open(self, scene):
        self.scene, self.load, self.pending = scene, START_LOAD, None
        self.sent, self.t = None, 0.0          # 출발한 차, 출발 뒤 지난 시간
        self.by_sensor = False                 # 버튼이 아니라 센서가 불렀는지
        self.refresh = self.net = 0.0
        self.net_on = online()
        self.think()

    def think(self):
        obs = observation(SCENES[self.scene], self.load)
        t0 = time.perf_counter()
        self.p = self.ai.prob_a(obs)
        self.times.append(1000 * (time.perf_counter() - t0))
        self.count += 1
        self.car = 0 if self.p >= 0.5 else 1
        self.nearest = Nearest().assign(obs)

    def set_load(self, load):
        """A에 탄 인원. 버튼과 센서가 함께 쓴다. 차가 움직이는 동안 바뀐 값은 돌아온 뒤 반영한다."""
        load = max(0, min(C.CAPACITY, int(load)))
        if self.sent is not None:
            self.pending = load
        elif load != self.load:
            self.load = load
            self.think()

    def press(self, name):
        if name in ("a", "b"):
            self.set_load((self.load if self.pending is None else self.pending) + (1 if name == "a" else -1))
        elif name == "hint":
            self.open((self.scene + 1) % len(SCENES))
        elif name == "start" and self.sent is None:
            self.sent, self.t, self.by_sensor = self.car, 0.0, False

    def sense(self, name):
        """센서 입력: person (앞에 사람이 왔다) -> 부르기, rider (한 명이 문을 지나갔다) -> 한 명 태우기."""
        if name == "rider":
            self.press("a")
        elif name == "person" and self.sent is None:
            self.press("start")
            self.by_sensor = True

    def tick(self, dt):
        self.net += dt
        if self.net >= NET_S:
            self.net, self.net_on = 0.0, online()
        if self.sent is not None:
            self.t += dt
            if self.t >= self._travel() + DOOR_S + STAY_S:
                self.sent = None
                if self.pending is not None:
                    load, self.pending = self.pending, None
                    self.set_load(load)
            return
        self.refresh += dt
        if self.refresh >= REFRESH_S:
            self.refresh = 0.0
            self.think()

    def _travel(self):
        _, floor_a, _, floor_b, _, _, floor, _ = SCENES[self.scene]
        return FLOOR_S * abs((floor_b if self.sent else floor_a) - floor)

    @property
    def arrived(self):
        return self.sent is not None and self.t >= self._travel()

    def snapshot(self):
        name, floor_a, to_a, floor_b, to_b, load_b, floor, direction = SCENES[self.scene]

        def car(at, to, n, first):
            return {"pos": float(at), "door": 0.0, "dir": 0 if not n else 1 if to > at else -1,
                    "exits": [[to, n]] if n else [],
                    "riders": [{"pid": first + i + i // 7, "mood": 0} for i in range(n)]}

        cars = [car(floor_a, to_a, self.load, 1), car(floor_b, to_b, load_b, 11)]
        waiting = [{"pid": 0, "floor": floor, "dir": direction, "car": self.car if self.sent is None else self.sent,
                    "mood": 0}]
        if self.sent is not None:
            car, travel = cars[self.sent], self._travel()
            step = min(1.0, self.t / travel) if travel else 1.0
            car["dir"] = 0 if car["pos"] == floor else 1 if floor > car["pos"] else -1
            car["pos"] = round(car["pos"] + (floor - car["pos"]) * step, 3)
            car["door"] = round(min(1.0, max(0.0, (self.t - travel) / DOOR_S)), 3)
            if self.t >= travel + DOOR_S + 0.5 and len(car["riders"]) < C.CAPACITY:      # 손님이 탄다
                car["riders"] = car["riders"] + [{"pid": 0, "mood": 0}]
                waiting = []
        ms = sorted(self.times)[len(self.times) // 2]
        return {"scene": self.scene, "scenes": len(SCENES), "name": name, "load": self.load, "capacity": C.CAPACITY,
                "floor": floor, "dir": direction, "p": round(self.p, 4), "car": self.car, "nearest": self.nearest,
                "sent": self.sent, "bySensor": self.by_sensor, "arrived": self.arrived, "ms": round(ms, 3), "count": self.count,
                "device": self.device, "online": self.net_on, "side": {"cars": cars, "waiting": waiting}}
