"""화면 흐름과 입력 처리 (화면 그리기 없음). 화면에는 snapshot()의 값만 전달한다.

title -> guide -> place -> level -> ready -> count -> play -> result
title -> panel (AI 배차기: 버튼과 센서로 AI의 판단을 바로 보여준다)
입력 이름: a, b, start, hint, back, home (키보드, 터치, 버튼 공통). 게임 중 start와 home은 일시정지다.
leave는 준비 버튼을 길게 누른 것으로, 어디서든 첫 화면으로 간다 (프로그램은 끄지 않는다).
"""
from __future__ import annotations

import random

from demo import record
from demo.match import ANGRY_S, HAPPY_S, HINTS, Match
from demo.panel import Panel
from demo.rounds import LEVELS
from lmsim import config as C
from lmsim.sim import CLOSING, DWELL, MOVING, OPENING

COUNT_S = 4.0      # 화면 전환 1초 + 3, 2, 1
LOCK_S = 0.9       # 화면 전환(문 닫힘/열림) 동안 입력을 무시하는 시간
SHORT_LOCK_S = 0.3 # 설명을 넘기거나 일시정지한 직후, 겹쳐 누른 입력을 무시하는 시간
PAGES = 3          # 게임 방법 쪽수
# 건물: 아파트, 회사, 학교, 실리콘밸리. 그림과 문구만 다르고 판과 규칙, AI는 같다 (내용은 web/places.js)
PLACES = ("apt", "office", "school", "valley")


def car_position(car, now):
    """층 사이를 이동 중이면 소수 층."""
    if car.phase != MOVING:
        return float(car.floor)
    done = 1.0 - (car.t_action_end - now) / C.SEG_TIME
    return car.floor + (car.next_floor - car.floor) * min(1.0, max(0.0, done))


def door_opening(car, now):
    """0 = 닫힘, 1 = 완전히 열림."""
    if car.phase == DWELL:
        return 1.0
    if car.phase == OPENING:
        return min(1.0, max(0.0, 1.0 - (car.t_action_end - now) / C.DOOR_OPEN))
    if car.phase == CLOSING:
        return min(1.0, max(0.0, (car.t_action_end - now) / C.DOOR_CLOSE))
    return 0.0


def mood(wait):
    return 0 if wait <= HAPPY_S else 1 if wait <= ANGRY_S else 2


class Game:
    def __init__(self, ai, record_path=record.PATH, place=PLACES[0]):
        self.ai, self.record_path = ai, record_path
        self.levels = list(LEVELS)
        self.place = PLACES.index(place)
        self.level = 0
        self.round = None
        self.last_round = {}
        self.n_round = 0
        self.match = self.result = None
        self.panel = Panel(ai)
        self.tested = {"a": False, "b": False}
        self.countdown = 0.0
        self.page = 0
        self.paused = False
        self.quit = False
        self.sensors = None        # 화면에 보여줄 센서 값 (부품이 없으면 None)
        self.go("title")

    def go(self, state):
        self.state, self.lock, self.paused = state, LOCK_S, False

    def press(self, name):
        if name == "leave":
            if self.state != "title":
                self.go("title")
            return
        if name == "b_hold":
            if self.state == "panel":
                self.panel.press("hint")
            return
        if self.lock > 0:
            return
        if self.paused:
            self._press_paused(name)
        elif self.state in ("count", "play") and name in ("start", "home"):
            self.paused, self.lock = True, SHORT_LOCK_S
        elif name == "home":
            if self.state == "title":
                self.quit = True
            else:
                self.go("title")
        elif self.state == "title":
            if name in ("a", "start"):
                self.show_guide()
            elif name == "b":
                self.panel.open(0)
                self.go("panel")
        elif self.state == "panel":
            if name == "back":
                self.go("title")
            else:
                self.panel.press(name)
        elif self.state == "guide":
            self._press_guide(name)
        elif self.state == "place":
            if name in ("a", "b"):
                self.place = (self.place + (1 if name == "b" else -1)) % len(PLACES)
            elif name == "start":
                self.go("level")
            elif name in ("back", "hint"):
                self.show_guide()
        elif self.state == "level":
            if name in ("a", "b"):
                self.level = (self.level + (1 if name == "b" else -1)) % len(self.levels)
            elif name == "start":
                self.tested = {"a": False, "b": False}
                self.go("ready")
            elif name == "back":
                self.go("place")
            elif name == "hint":
                self.show_guide()
        elif self.state == "ready":
            if name in ("a", "b"):
                self.tested[name] = True
            elif name == "start":
                self.start(again=False)
            elif name == "back":
                self.go("level")
        elif self.state == "play":
            if name in ("a", "b"):
                self.match.choose(0 if name == "a" else 1)
            elif name == "hint":
                self.match.use_hint()
        elif self.state == "result":
            if name == "a":
                self.start(again=True)
            elif name == "b":
                self.go("place")
            elif name == "start":
                self.go("title")

    def sense(self, name):
        """센서는 배차기에서만 쓴다. 게임 중에는 지나가는 사람이 멈춤을 누르지 않게 무시한다."""
        if self.state == "panel" and self.lock <= 0:
            self.panel.sense(name)

    def show_guide(self):
        self.page = 0
        self.go("guide")

    def _press_guide(self, name):
        """A나 뒤로 이전, 준비 다음, B 건너뛰기."""
        page = self.page + {"a": -1, "back": -1, "start": 1}.get(name, 0)
        if name == "b" or page == PAGES:
            self.go("place")
        elif page < 0:
            self.go("title")
        elif page != self.page:
            self.page, self.lock = page, SHORT_LOCK_S

    def _press_paused(self, name):
        """준비 계속, A 같은 판 처음부터, B나 Esc 그만하기."""
        if name == "start":
            self.paused, self.lock = False, SHORT_LOCK_S
        elif name == "a":
            self.start(again=True)
        elif name in ("b", "home"):
            self.go("title")

    def start(self, again):
        """again이면 방금 한 판을 다시, 아니면 직전과 다른 판을 고른다."""
        level = self.levels[self.level]
        _, pattern, rounds = LEVELS[level]
        if not again:
            self.round = random.choice([i for i in range(len(rounds)) if i != self.last_round.get(level)])
            self.last_round[level] = self.round
        self.match = Match(self.ai, rounds[self.round], pattern)
        self.n_round += 1
        self.result = None
        self.countdown = COUNT_S
        self.go("count")

    def tick(self, dt):
        self.lock = max(0.0, self.lock - dt)
        if self.paused:
            return
        if self.state == "panel":
            self.panel.tick(dt)
        elif self.state == "count":
            self.countdown -= dt
            if self.countdown <= 0:
                self.state, self.lock = "play", 0.0
        elif self.state == "play":
            self.match.advance(dt)
            if self.match.over:
                self.finish()

    def finish(self):
        m = self.match
        mine, theirs = m.scores()
        turn = m.turning_point()
        level = self.levels[self.level]
        first = level not in record.load(self.record_path)
        best = record.update(level, theirs - mine, self.record_path)
        self.result = {
            "winner": m.winner(), "grade": m.grade(), "combo": m.best_combo,
            "record": best and (not first or mine < theirs),      # 첫 판을 졌다면 기록만 남긴다
            "turn": None if turn is None else dict(zip(("n", "floor", "dir", "mine", "ai", "delta"), turn)),
        }
        self.go("result")

    def leds(self):
        """버튼 옆 LED (A, B): 준비 화면에서는 눌러본 버튼, 게임 중에는 호출을 맡은 차, 배차기에서는 AI가 고른 차."""
        if self.state == "panel":
            car = self.panel.car if self.panel.sent is None else self.panel.sent
            return [car == 0, car == 1]
        if self.state == "ready":
            return [self.tested["a"], self.tested["b"]]
        if self.state == "play":
            return [bool(car.assigned) for car in self.match.human.cars]
        return [False, False]

    # ------------------------------------------------------------ 화면용 값
    def snapshot(self):
        best = record.load(self.record_path)
        out = {"state": self.state, "level": self.level, "tested": self.tested,
               "page": self.page, "place": PLACES[self.place], "paused": self.paused,
               "levels": [{"id": k, "best": best.get(k)} for k in self.levels]}
        if self.match is not None and self.state in ("count", "play", "result"):
            out["countdown"] = max(0.0, self.countdown)
            out["match"] = self._match()
        if self.state == "panel":
            out["panel"] = dict(self.panel.snapshot(), sensors=self.sensors)
        if self.state == "result":
            out["result"] = self.result
        return out

    def _match(self):
        m = self.match
        mine, theirs = m.scores()
        out = {"round": self.n_round, "me": self._side(m.human, mine), "ai": self._side(m.ai, theirs),
               "combo": m.combo, "hints": m.hints_left, "maxHints": HINTS, "capacity": C.CAPACITY, "nPicks": len(m.log),
               "call": None, "hint": None, "pick": None, "aiPick": None}
        if m.call is not None:
            floor, direction = m.call.new_call
            out["call"] = {"floor": floor, "dir": direction, "left": max(0.0, m.time_left / m.choice_limit_s),
                           "pid": m.human.waiting[(floor, direction)][0]}
        if m.hint is not None:
            out["hint"] = {"car": m.hint[0], "sure": m.hint[1]}
        if m.log:
            obs, k, auto = m.log[-1]
            out["pick"] = {"floor": obs.new_call[0], "dir": obs.new_call[1], "car": k, "auto": auto}
        if m.ai_seat.last is not None:
            floor, direction, k, sure = m.ai_seat.last
            out["aiPick"] = {"n": m.ai_seat.n, "floor": floor, "dir": direction, "car": k, "sure": sure}
        return out

    def _side(self, sim, score):
        m = self.match
        waiting = []
        for (floor, direction), queue in sorted(sim.waiting.items()):
            owner = sim.hall_calls.get((floor, direction), {}).get("car")
            if owner is None:       # 문이 열려 지금 타는 중이면 그 차
                owner = next((c.idx for c in sim.cars if c.floor == floor and c.serve_dir == direction
                              and c.phase in (OPENING, DWELL)), None)
            waiting += [{"pid": pid, "floor": floor, "dir": direction, "car": owner,
                         "mood": mood(m.wait_of(sim.pax[pid]))} for pid in queue]
        cars = [{"pos": round(car_position(c, m.clock), 3), "door": round(door_opening(c, m.clock), 3),
                 "dir": c.direction,
                 # 내릴 층과 인원. 지금 타는 중이라 아직 누르지 않은 층도 탄 사람 기준으로 보인다
                 "exits": [[f, sum(sim.pax[pid].dest == f for pid in c.onboard)]
                           for f in sorted({sim.pax[pid].dest for pid in c.onboard})],
                 "riders": [{"pid": pid, "mood": mood(m.wait_of(sim.pax[pid]))} for pid in c.onboard]}
                for c in sim.cars]
        return {"score": score, "angry": m.n_angry(sim), "cars": cars, "waiting": waiting}
