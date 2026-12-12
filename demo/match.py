"""나 vs AI 대결 진행 (화면 없음). 같은 승객 목록을 시뮬레이터 2개에 넣고 같은 시계로 함께 진행한다."""
from __future__ import annotations

from lmsim.policies import Nearest
from lmsim.scenario import from_list
from lmsim.sim import DONE, EV_ARRIVAL, IDLE, Simulator
from lmsim.validate import InvariantError, check_state

SPEED = 3.0            # 실제 1초 = 시뮬레이션 3초
CHOICE_LIMIT_S = 5.0   # 배차 제한 시간 (실제 초)
INIT_FLOORS = (1, 10)
HAPPY_S, ANGRY_S = 15.0, 30.0   # 이보다 짧게 기다리면 만족, 길게 기다리면 화남 (시뮬레이션 초)
HINTS = 3


class HumanSimulator(Simulator):
    """새 호출이 생기면 choose()가 불릴 때까지 이벤트를 보류하는 시뮬레이터. 운행 규칙은 그대로다."""

    def __init__(self, scenario, **kw):
        super().__init__(scenario, None, **kw)
        self.call = None       # 배차를 기다리는 호출의 Observation
        self._held = None
        self._check = self.check

    def _register_call(self, key):
        self.hall_calls[key] = {"t": self.now, "car": None}
        self.call = self.observe(key)
        # 큐를 비워 step_until을 멈춘다. 미배정 호출이 있는 동안은 불변조건 검사도 미룬다.
        self._held, self._q = self._q, []
        self.check = False

    def choose(self, k):
        if self.call is None:
            raise InvariantError("no call to assign")
        if k not in range(len(self.cars)):
            raise InvariantError("invalid car %r" % (k,))
        key = self.call.new_call
        self._q, self._held, self.call = self._held, None, None
        self.hall_calls[key]["car"] = k
        car = self.cars[k]
        car.assigned.add(key)
        self.n_decisions += 1
        if self.record:
            self.decisions.append((self.now, key, k))
        if car.phase == IDLE:
            self._decide(car)
        self.check = self._check
        if self.check:
            check_state(self)


class Match:
    def __init__(self, ai_policy, passengers, pattern="general", speed=SPEED, choice_limit_s=CHOICE_LIMIT_S):
        self.scenario = from_list(passengers, pattern)
        self._kw = dict(init_floors=INIT_FLOORS, warmup_s=0, measure_s=passengers[-1][0] + 1)
        self.ai_policy = ai_policy
        self.human = HumanSimulator(self.scenario, record_decisions=True, **self._kw)
        self.ai_seat = _Seat(ai_policy)
        self.ai = Simulator(self.scenario, self.ai_seat, record_decisions=True, **self._kw)
        for sim in (self.human, self.ai):
            for p in sim.pax:
                sim._push(p.t_arrive, EV_ARRIVAL, p.pid)
        self.speed, self.choice_limit_s = speed, choice_limit_s
        self.clock = 0.0            # 시뮬레이션 초 (양쪽 공통)
        self.time_left = choice_limit_s
        self.n_auto = 0             # 시간 초과로 자동 배정된 횟수
        self.log = []               # 내 배차 기록 (Observation, 차, 자동 여부)
        self.hints_left = HINTS
        self.hint = None            # 지금 호출에 대한 힌트 (차, 확신 0.5~1)
        self.combo = self.best_combo = 0
        self._boarded = set()

    @property
    def call(self):
        return self.human.call

    @property
    def over(self):
        return all(p.state == DONE for sim in (self.human, self.ai) for p in sim.pax)

    def choose(self, k, auto=False):
        """배차를 기다리는 호출이 있을 때만 적용하고, 적용했는지 반환한다."""
        if self.call is None:
            return False
        self.log.append((self.call, k, auto))
        self.human.choose(k)
        self.n_auto += auto
        self.time_left = self.choice_limit_s
        self.hint = None
        return True

    def use_hint(self):
        """내 화면의 지금 상황에서 AI라면 고를 차를 알려준다."""
        if self.call is None or self.hint is not None or self.hints_left == 0:
            return False
        p = self.ai_policy.prob_a(self.call)
        self.hint = (0, p) if p >= 0.5 else (1, 1.0 - p)
        self.hints_left -= 1
        return True

    def advance(self, real_s):
        """실제 시간 real_s초만큼 진행. 배차를 고르는 동안에는 양쪽 시계가 모두 멈춘다."""
        if self.over:
            return
        if self.call is not None:
            self.time_left -= real_s
            if self.time_left <= 0:
                self.choose(Nearest().assign(self.call), auto=True)
            return
        target = self.clock + real_s * self.speed
        self.human.step_until(target)
        self.clock = self.human.now if self.call is not None else target
        self.ai.step_until(self.clock)
        self._update_combo()

    def _update_combo(self):
        new = [p for p in self.human.pax if p.t_board_start is not None and p.pid not in self._boarded]
        for p in sorted(new, key=lambda p: (p.t_board_start, p.pid)):
            self._boarded.add(p.pid)
            self.combo = self.combo + 1 if p.t_board_start - p.t_arrive <= HAPPY_S else 0
            self.best_combo = max(self.best_combo, self.combo)

    def wait_of(self, p):
        return (self.clock if p.t_board_start is None else p.t_board_start) - p.t_arrive

    def mean_wait(self, sim):
        """지금까지 도착한 승객의 평균 대기시간. 아직 기다리는 승객은 현재까지의 시간으로 센다."""
        waits = [self.wait_of(p) for p in sim.pax if p.t_arrive <= self.clock]
        return sum(waits) / len(waits) if waits else 0.0

    def n_angry(self, sim):
        return sum(p.t_arrive <= self.clock and self.wait_of(p) > ANGRY_S for p in sim.pax)

    def scores(self):
        """화면에 표시하는 0.01초 단위의 (나, AI) 평균 대기시간."""
        return round(self.mean_wait(self.human), 2), round(self.mean_wait(self.ai), 2)

    def winner(self):
        mine, theirs = self.scores()
        return "draw" if mine == theirs else "human" if mine < theirs else "ai"

    def grade(self):
        mine, theirs = self.scores()
        return "S" if mine < theirs else "A" if mine <= theirs * 1.1 else "B" if mine <= theirs * 1.3 else "C"

    def _replay(self, choices):
        """처음 배차들은 choices대로, 그 뒤는 AI가 고른 운행의 평균 대기시간."""
        sim = Simulator(self.scenario, _Replay(choices, self.ai_policy), **self._kw)
        return sim.run().metrics["mean_wait"]

    def turning_point(self):
        """승패를 가장 크게 가른 내 배차. 없으면 None.

        같은 상황에서 AI와 다르게 고른 배차마다, 그 선택만 AI 것으로 바꾸고 이후는 둘 다 AI가 고르게 해 비교한다.
        반환: (몇 번째, 층, 방향, 내 선택, AI 선택, 평균 대기 변화 초). 양수면 내 선택이 손해, 음수면 이득.
        """
        picks = [k for _, k, _ in self.log]
        found = []
        for i, (obs, k, _) in enumerate(self.log):
            other = self.ai_policy.assign(obs)
            if other != k:
                delta = self._replay(picks[:i] + [k]) - self._replay(picks[:i] + [other])
                found.append((i + 1,) + tuple(obs.new_call) + (k, other, delta))
        if not found:
            return None
        won = self.winner() == "human"
        best = min(found, key=lambda x: x[-1]) if won else max(found, key=lambda x: x[-1])
        return best if (best[-1] < -0.05 if won else best[-1] > 0.05) else None


class _Seat:
    """AI 자리: 화면에 보여줄 마지막 판단 (층, 방향, 차, 확신)을 기억한다."""
    name = "ai_seat"

    def __init__(self, policy):
        self.policy, self.last, self.n = policy, None, 0

    def assign(self, obs):
        p = self.policy.prob_a(obs)
        k = 0 if p >= 0.5 else 1
        self.last = tuple(obs.new_call) + (k, p if k == 0 else 1.0 - p)
        self.n += 1
        return k


class _Replay:
    name = "replay"

    def __init__(self, choices, then):
        self.choices, self.then, self.i = choices, then, 0

    def assign(self, obs):
        self.i += 1
        return self.choices[self.i - 1] if self.i <= len(self.choices) else self.then.assign(obs)
