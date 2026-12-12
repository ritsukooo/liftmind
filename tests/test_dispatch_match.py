"""배차 대결 진행: 기존 시뮬레이터와 같은 결과, 같은 승객, 시간 초과 처리, 고르는 동안 정지."""
import os
import tempfile
import unittest

try:
    import numpy  # noqa: F401
except ImportError:
    numpy = None

from demo import record
from demo.hardware import Hardware
from demo.match import HINTS, HumanSimulator, Match
from demo.rounds import LEVELS
from lmsim import config as C
from lmsim.policies import ETA, Nearest
from lmsim.scenario import generate
from lmsim.sim import Simulator

DEV = C.SEED_RANGES["dev"][0]


PASSENGERS = LEVELS["normal"][2][0]


class FakeAi(ETA):
    """ETA로 고르고 확률을 흉내 낸다 (NumPy 없이 진행 규칙만 검사)."""

    def prob_a(self, obs):
        return 0.8 if self.assign(obs) == 0 else 0.3


AI = FakeAi(1.0)


def play(match, chooser=None, dt=0.033):
    for _ in range(100000):
        if match.over:
            return match
        if match.call is not None and chooser is not None:
            match.choose(chooser(match.call))
        else:
            match.advance(dt)
    raise AssertionError("match did not finish")


class TestDispatchMatch(unittest.TestCase):
    def test_human_simulator_matches_original(self):
        """같은 선택을 하면 만차 재등록이 있는 혼잡 상황에서도 원래 시뮬레이터와 결과가 같다."""
        for pattern, rate in (("up_peak", 14.0), ("general", 11.0)):
            sc = generate(pattern, rate, DEV + 95, "dev", duration_s=600)
            kw = dict(warmup_s=0, measure_s=600, record_decisions=True)
            want = Simulator(sc, ETA(1.0), **kw).run()
            sim = HumanSimulator(sc, **kw)
            for p in sim.pax:
                sim._push(p.t_arrive, 0, p.pid)
            sim.step_until(sim.t_hard_end)
            while sim.call is not None:
                sim.choose(ETA(1.0).assign(sim.call))
                sim.step_until(sim.t_hard_end)
            got = sim._result(0.0)
            self.assertEqual(got.decisions, want.decisions)
            self.assertEqual(got.metrics, want.metrics)

    def test_same_choices_draw(self):
        m = play(Match(AI, PASSENGERS), AI.assign)
        self.assertEqual([(p.t_arrive, p.origin, p.dest) for p in m.human.pax], list(PASSENGERS))
        self.assertEqual([(p.t_arrive, p.origin, p.dest) for p in m.ai.pax], list(PASSENGERS))
        self.assertEqual(m.human.decisions, m.ai.decisions)
        self.assertEqual(m.winner(), "draw")
        self.assertAlmostEqual(m.mean_wait(m.ai), m.ai._result(0.0).metrics["mean_wait"])

    def test_clock_stops_while_choosing(self):
        m = Match(AI, PASSENGERS)
        m.advance(0.1)
        self.assertIsNotNone(m.call)
        clock = m.clock
        m.advance(2.0)
        self.assertEqual(m.clock, clock)
        self.assertIsNotNone(m.call)
        self.assertAlmostEqual(m.time_left, m.choice_limit_s - 2.0)
        self.assertTrue(m.choose(0))
        self.assertEqual(m.time_left, m.choice_limit_s)
        self.assertFalse(m.choose(1))        # 호출이 없을 때 누른 키는 무시

    def test_timeout_assigns_nearest(self):
        m = play(Match(AI, PASSENGERS))
        self.assertGreater(m.n_auto, 0)
        self.assertEqual(m.n_auto, m.human.n_decisions)
        same = play(Match(AI, PASSENGERS), Nearest().assign)
        self.assertEqual(m.human.decisions, same.human.decisions)

    def test_rounds_are_valid(self):
        for name, pattern, rounds in LEVELS.values():
            self.assertIn(pattern, C.PATTERNS)
            self.assertGreaterEqual(len(rounds), 2)
            for ps in rounds:
                self.assertEqual([p[0] for p in ps], sorted(p[0] for p in ps))
                self.assertTrue(all(1 <= o <= 10 and 1 <= d <= 10 and o != d for _, o, d in ps))
                self.assertTrue(play(Match(AI, ps, pattern), AI.assign).over)

    def test_hints(self):
        m = Match(AI, PASSENGERS)
        self.assertFalse(m.use_hint())       # 호출이 없으면 쓰지 않는다
        used = 0
        while not m.over:
            if m.call is None:
                m.advance(0.033)
                continue
            if m.use_hint():
                used += 1
                self.assertEqual(m.hint[0], AI.assign(m.call))
                self.assertAlmostEqual(m.hint[1], 0.8 if m.hint[0] == 0 else 0.7)
                self.assertFalse(m.use_hint())   # 같은 호출에 두 번 쓰지 않는다
            m.choose(0)
            self.assertIsNone(m.hint)
        self.assertEqual(used, HINTS)

    def test_combo_and_grade(self):
        m = play(Match(AI, PASSENGERS), AI.assign)
        waits = [p.t_board_start - p.t_arrive for p in sorted(m.human.pax, key=lambda p: (p.t_board_start, p.pid))]
        best = run = 0
        for w in waits:
            run = run + 1 if w <= 15.0 else 0
            best = max(best, run)
        self.assertEqual(m.best_combo, best)
        self.assertEqual(m.grade(), "A")         # 무승부
        self.assertIsNone(m.turning_point())     # AI와 똑같이 골랐다

    def test_turning_point_blames_the_different_choice(self):
        m = Match(AI, PASSENGERS)
        while not m.over:
            if m.call is None:
                m.advance(0.033)
            else:
                k = AI.assign(m.call)
                m.choose(1 - k if len(m.log) == 4 else k)     # 5번째만 AI와 반대로
        self.assertEqual(m.winner(), "ai")
        turn = m.turning_point()
        self.assertEqual(turn[0], 5)
        self.assertEqual(turn[3], 1 - turn[4])
        # 나머지는 AI와 같으므로 변화량이 최종 점수 차이와 같다
        self.assertAlmostEqual(turn[5], m.mean_wait(m.human) - m.mean_wait(m.ai))

    def test_record(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "best.json")
            self.assertTrue(record.update("easy", -1.0, path))
            self.assertFalse(record.update("easy", -2.0, path))
            self.assertTrue(record.update("easy", 0.5, path))
            self.assertEqual(record.load(path), {"easy": 0.5})
            with open(path, "w") as f:
                f.write("broken")
            self.assertEqual(record.load(path), {})

    def test_hardware(self):
        class Device:
            def __init__(self, pin, **kw):
                self.lit, self.closed = False, False

            def on(self):
                self.lit = True

            def off(self):
                self.lit = False

            def close(self):
                self.closed = True

        hw = Hardware(Device, Device)
        self.assertIsNone(hw.error)
        for button in hw.buttons:
            button.when_pressed()
        self.assertEqual(hw.pressed(), ["a", "b", "start", "hint"])
        self.assertEqual(hw.pressed(), [])
        hw.show([True, False])
        self.assertEqual([led.lit for led in hw.leds], [True, False])

        def broken(*args, **kw):
            raise RuntimeError("no pin")
        bad = Hardware(broken, broken)
        self.assertIn("no pin", bad.error)
        bad.show([True, True])                   # 부품이 없어도 멈추지 않는다
        self.assertEqual(bad.pressed(), [])

    @unittest.skipIf(numpy is None, "NumPy 필요")
    def test_ai_player_matches_student_policy(self):
        from demo.ai import load_ai
        from lmsim.mlp import StudentPolicy
        ai = load_ai()
        for _, pattern, rounds in LEVELS.values():
            m = play(Match(ai, rounds[0], pattern), StudentPolicy(ai.model).assign)
            self.assertEqual(m.human.decisions, m.ai.decisions)


if __name__ == "__main__":
    unittest.main()
