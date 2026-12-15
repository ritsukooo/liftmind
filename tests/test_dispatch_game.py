"""대결 게임의 화면 흐름, 화면용 값, 로컬 서버."""
import http.client
import json
import os
import tempfile
import threading
import unittest

try:
    import numpy  # noqa: F401
except ImportError:
    numpy = None

from demo.game import Game
from lmsim.policies import ETA


class FakeAi(ETA):
    def prob_a(self, obs):
        return 0.8 if self.assign(obs) == 0 else 0.3


class GameCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.game = Game(FakeAi(1.0), os.path.join(self.dir.name, "best.json"))
        self.game.tick(1.0)

    def tearDown(self):
        self.dir.cleanup()

    def go(self, *names):
        for name in names:
            self.game.press(name)
            self.game.tick(1.0)       # 화면 전환 잠금 해제

    def start(self):
        self.go("start", "b", "start", "start", "a", "b", "start")
        while self.game.state == "count":
            self.game.tick(0.1)

    def finish(self):
        for _ in range(100000):
            if self.game.state == "result":
                return
            if self.game.match.call is not None:
                self.game.press("a")
            self.game.tick(0.05)
        self.fail("game did not finish")


class TestFlow(GameCase):
    def test_screens(self):
        self.assertEqual(self.game.state, "title")
        self.go("start")
        self.assertEqual((self.game.state, self.game.page), ("guide", 0))
        self.go("start", "start", "a")
        self.assertEqual((self.game.state, self.game.page), ("guide", 1))
        self.go("start", "start")
        self.assertEqual((self.game.state, self.game.snapshot()["place"]), ("place", "apt"))
        self.go("a")
        self.assertEqual(self.game.snapshot()["place"], "valley")
        self.go("b", "b", "start")
        self.assertEqual((self.game.state, self.game.snapshot()["place"]), ("level", "office"))
        self.go("b", "b", "b", "a")
        self.assertEqual(self.game.level, 2)
        self.go("b", "start")
        self.assertEqual((self.game.state, self.game.level), ("ready", 0))
        self.go("a")
        self.assertEqual(self.game.leds(), [True, False])
        self.go("b", "start")
        self.assertEqual(self.game.state, "count")
        self.go("home")
        self.assertTrue(self.game.paused)
        self.go("home")
        self.assertEqual(self.game.state, "title")
        self.assertFalse(self.game.quit)
        self.go("home")
        self.assertTrue(self.game.quit)

    def test_input_is_ignored_during_transition(self):
        self.game.press("start")
        self.game.press("start")      # 두 번 눌러도 한 화면만 넘어간다
        self.assertEqual((self.game.state, self.game.page), ("guide", 0))

    def test_guide_can_be_skipped_or_left(self):
        self.go("start", "a")
        self.assertEqual(self.game.state, "title")
        self.go("start", "b")
        self.assertEqual(self.game.state, "place")

    def test_back_button(self):
        for name in ("back", "hint"):             # 실제 부품에는 뒤로가기가 없어 힌트 버튼도 받는다
            self.go("start", "b", name)
            self.assertEqual((self.game.state, self.game.page), ("guide", 0))
            self.go("home")
        self.go("start", "b", "start", "hint")    # 난이도에서도 설명을 볼 수 있다
        self.assertEqual((self.game.state, self.game.page), ("guide", 0))
        self.go("b", "start", "back")
        self.assertEqual(self.game.state, "place")
        self.go("home")
        self.go("start", "start", "back", "back")
        self.assertEqual(self.game.state, "title")
        self.go("start", "b", "start", "start", "hint")
        self.assertEqual(self.game.state, "ready")
        self.go("back")
        self.assertEqual(self.game.state, "level")

    def test_pause_stops_everything(self):
        self.start()
        while self.game.match.call is None:
            self.game.tick(0.05)
        m, first = self.game.match, self.game.round
        self.go("start")
        self.assertTrue(self.game.snapshot()["paused"])
        before = (m.clock, m.time_left, len(m.log))
        for _ in range(100):
            self.game.tick(0.1)
        self.game.press("hint")
        self.assertEqual((m.clock, m.time_left, len(m.log)), before)
        self.assertIsNone(m.hint)
        self.go("start")                          # 계속: 같은 판이 이어진다
        self.assertFalse(self.game.paused)
        self.assertIs(self.game.match, m)
        self.assertLess(m.time_left, before[1])
        self.go("start", "a")                     # 멈추고 같은 판 처음부터
        self.assertEqual((self.game.state, self.game.round, self.game.paused), ("count", first, False))
        self.assertIsNot(self.game.match, m)
        self.go("start")                          # 카운트다운도 멈춘다
        left = self.game.countdown
        self.game.tick(5.0)
        self.assertEqual((self.game.state, self.game.countdown), ("count", left))
        self.go("b")
        self.assertEqual((self.game.state, self.game.quit), ("title", False))

    def test_result_choices(self):
        self.start()
        first = self.game.round
        self.finish()
        self.game.tick(1.0)
        self.go("a")
        self.assertEqual((self.game.state, self.game.round), ("count", first))     # 같은 판 다시
        while self.game.state == "count":
            self.game.tick(0.1)
        self.finish()
        self.game.tick(1.0)
        self.go("b")
        self.assertEqual(self.game.state, "place")
        self.go("start", "start", "start")
        self.assertEqual(self.game.state, "count")
        self.assertNotEqual(self.game.round, first)       # 새로 시작하면 다른 판

    def test_snapshot_is_consistent(self):
        self.start()
        for _ in range(3000):
            if self.game.state != "play":
                break
            if self.game.match.call is not None:
                self.game.press("b")
            self.game.tick(0.05)
            snap = json.loads(json.dumps(self.game.snapshot()))["match"]
            for side, sim in ((snap["me"], self.game.match.human), (snap["ai"], self.game.match.ai)):
                inside = sum(len(c["riders"]) for c in side["cars"])
                self.assertEqual(sim.n_arrived, len(side["waiting"]) + inside + sim.n_done)
                for c in side["cars"]:
                    self.assertEqual(sum(n for _, n in c["exits"]), len(c["riders"]))
                    self.assertTrue(1 <= c["pos"] <= 10 and 0 <= c["door"] <= 1)
            if snap["call"] is None:      # 배차를 마쳤으면 모든 손님에게 담당 차가 있다
                self.assertTrue(all(p["car"] is not None for p in snap["me"]["waiting"]))
        self.assertEqual(self.game.state, "result")
        self.assertIn(self.game.snapshot()["result"]["grade"], "SABC")


class TestPanel(GameCase):
    def test_load_changes_are_judged_again(self):
        self.go("b")
        self.assertEqual(self.game.state, "panel")
        panel, before = self.game.panel, self.game.panel.count
        self.game.press("a")
        self.assertEqual(panel.load, 3)
        self.assertEqual(panel.count, before + 1)
        panel.set_load(99)
        self.assertEqual(panel.load, 8)
        panel.set_load(-1)
        self.assertEqual(panel.load, 0)
        self.assertEqual(json.loads(json.dumps(self.game.snapshot()))["panel"]["load"], 0)

    def test_call_sends_the_chosen_car_and_comes_back(self):
        self.go("b")
        panel = self.game.panel
        self.game.press("start")
        car = panel.sent
        self.assertEqual(car, panel.car)
        self.assertEqual(self.game.leds(), [car == 0, car == 1])
        panel.set_load(5)                         # 움직이는 동안 들어온 센서 값은 돌아온 뒤 반영한다
        self.assertEqual(panel.load, 2)
        for _ in range(200):
            self.game.tick(0.05)
            if panel.arrived:
                self.assertEqual(panel.snapshot()["side"]["cars"][car]["pos"], panel.snapshot()["floor"])
        self.assertIsNone(panel.sent)
        self.assertEqual(panel.load, 5)
        self.go("hint")
        self.assertEqual(panel.scene, 1)
        self.go("back")
        self.assertEqual(self.game.state, "title")

    def test_holding_b_changes_the_scene_only_on_the_panel(self):
        self.go("b")
        self.go("b_hold")
        self.assertEqual((self.game.state, self.game.panel.scene, self.game.panel.load), ("panel", 1, 2))
        self.go("leave")
        self.start()
        self.go("b_hold")                         # 게임에서는 아무 일도 하지 않는다
        self.assertEqual((self.game.state, self.game.paused), ("play", False))

    def test_sensors_work_only_on_the_panel(self):
        self.go("b")
        self.game.sense("rider")
        self.assertEqual(self.game.panel.load, 3)
        self.game.sense("person")
        self.assertIsNotNone(self.game.panel.sent)
        self.assertTrue(self.game.snapshot()["panel"]["bySensor"])
        self.go("leave")
        self.assertEqual(self.game.state, "title")
        self.go("leave")                          # 길게 눌러도 프로그램은 꺼지지 않는다
        self.assertFalse(self.game.quit)
        self.start()
        self.game.sense("person")                 # 게임 중에 사람이 지나가도 멈추지 않는다
        self.game.sense("rider")
        self.assertEqual((self.game.state, self.game.paused), ("play", False))
        self.go("leave")
        self.assertEqual(self.game.state, "title")

    @unittest.skipIf(numpy is None, "NumPy 필요")
    def test_student_changes_its_mind_in_the_shown_scenes(self):
        from demo.ai import load_ai
        from demo.panel import SCENES, observation
        ai = load_ai()
        picks = ["".join("AB"[ai.assign(observation(scene, n))] for n in range(9)) for scene in SCENES]
        self.assertEqual(picks, ["AAAAAABBB", "AAAAAAAAB", "ABBBBBBBB", "AAAAAAABB", "AAAAAABBB", "AAAAAAABB",
                                 "AAABBBBBB"])


class TestPlaces(GameCase):
    def test_every_place_is_drawn_and_plays_the_same(self):
        from demo.game import PLACES
        web = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo", "web")
        texts = []
        for name in ("places.js", "themes.css"):
            with open(os.path.join(web, name), encoding="utf-8") as f:
                texts.append(f.read())
        for place in PLACES:
            self.assertIn("\n  %s: {" % place, texts[0])
            self.assertIn("data-theme=%s]" % place, texts[1])
            game = Game(FakeAi(1.0), os.path.join(self.dir.name, "best.json"), place)
            self.assertEqual((game.snapshot()["place"], game.levels), (place, self.game.levels))


@unittest.skipIf(numpy is None, "NumPy 필요")
class TestServer(GameCase):
    def setUp(self):
        super().setUp()
        from demo.dispatch_game import App, make_server
        self.app = App(self.game)
        self.server = make_server(self.app)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.app.stopped.set()
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def ask(self, method, path, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=5)
        try:
            conn.request(method, path, headers=headers or {})
            res = conn.getresponse()
            return res.status, res.read()
        finally:
            conn.close()

    def test_files_and_input(self):
        from demo.dispatch_game import FILES
        for path in FILES:
            status, body = self.ask("GET", path)
            self.assertEqual(status, 200)
            self.assertGreater(len(body), 100)
        self.assertEqual(self.ask("GET", "/../match.py")[0], 404)
        as_json = {"Content-Type": "application/json"}
        self.assertEqual(self.ask("POST", "/press/start")[0], 415)
        self.assertEqual(self.ask("POST", "/press/reboot", as_json)[0], 404)
        self.assertEqual(self.game.state, "title")
        self.assertEqual(self.ask("POST", "/press/start", as_json)[0], 200)
        self.assertEqual(self.game.state, "guide")


if __name__ == "__main__":
    unittest.main()
