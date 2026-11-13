"""Rollout 교사 검증: 실제 상태 불변, 미래·숨은 목적지 비의존, 공통 가상 미래, 재현성, 동률 규칙."""
import unittest
from collections import defaultdict

from lmsim import config as C
from lmsim.policies import ETA
from lmsim.rollout import Rollout, build_virtual, sample_world
from lmsim.scenario import PassengerSpec, Scenario, derive_rng, generate
from lmsim.sim import Simulator
from lmsim.validate import check_state

DEV = C.SEED_RANGES["dev"][0]
K_TEST = 4


def short_scenario(pattern="lunch", rate=8.0, seed=DEV + 30, dur=600.0):
    return generate(pattern, rate, seed, "dev", duration_s=dur)


def run_short(sc, policy, **kw):
    s = Simulator(sc, policy, warmup_s=0.0, measure_s=sc.passengers[-1].t + 1,
                  record_decisions=True, **kw)
    return s, s.run()


def fingerprint(sim):
    return (sim.now, sim._seq, tuple(sorted(sim._q)),
            tuple((c.floor, c.direction, c.phase, c.door, tuple(c.onboard), frozenset(c.car_calls),
                   frozenset(c.assigned), c.serve_dir, c.next_floor, c.t_action_end, c.pending, c.xfer)
                  for c in sim.cars),
            tuple((k, tuple(q)) for k, q in sorted(sim.waiting.items())),
            tuple(sorted((k, v["t"], -1 if v["car"] is None else v["car"])
                         for k, v in sim.hall_calls.items())),
            tuple((p.state, p.t_board_start, p.dest, p.car) for p in sim.pax),
            sim.n_arrived, sim.n_done)


class Probe:
    """실제 시뮬레이터 상태를 교사 호출 전후로 비교."""
    name = "probe"

    def __init__(self, inner):
        self.inner, self.sim, self.checked, self.obs_log = inner, None, 0, []

    def reset(self):
        self.inner.reset()

    def assign(self, obs):
        before = fingerprint(self.sim)
        k = self.inner.assign(obs)
        assert fingerprint(self.sim) == before, "teacher mutated real simulator"
        self.checked += 1
        self.obs_log.append(obs)
        return k


class TestRollout(unittest.TestCase):
    def test_default_base_is_frozen_eta(self):
        self.assertEqual(Rollout().base_w, 1.0)

    def test_real_state_untouched_and_virtual_valid(self):
        sc = short_scenario()
        probe = Probe(Rollout(K=K_TEST, base_w=1.0, seed=1, check_virtual=True))
        s = Simulator(sc, probe, warmup_s=0.0, measure_s=600.0)
        probe.sim = s
        res = s.run()                                   # 실제 시뮬레이터 검증기도 켜짐
        self.assertGreater(probe.checked, 20)
        self.assertEqual(res.unfinished, 0)
        for obs in probe.obs_log[::5]:                  # 주입 직후 가상 상태도 불변조건 만족
            w = sample_world(obs, derive_rng("t", obs.time), 120.0)
            for c in range(len(obs.cars)):
                check_state(build_virtual(obs, w, c, 1.0, check=True))

    def test_world_construction(self):
        sc = short_scenario()
        probe = Probe(ETA(1.0))
        s = Simulator(sc, probe, warmup_s=0.0, measure_s=600.0)
        probe.sim = s
        s.run()
        for obs in probe.obs_log:
            w = sample_world(obs, derive_rng("t", obs.time), 120.0)
            self.assertGreaterEqual(len(w.waiting), len(obs.hall_calls))      # G1 v2: 호출당 1명 이상
            alighting = sum(1 for c in obs.cars if c.phase == "DWELL" and c.xfer_kind == "alight")
            self.assertEqual(len(w.onboard), sum(c.load for c in obs.cars) - alighting)
            for c in obs.cars:
                dests = {d for ci, d in w.onboard if ci == c.idx}
                self.assertTrue(set(c.car_calls) <= dests)
            self.assertTrue(all(obs.time < t <= obs.time + 120.0 for t, _, _ in w.future))
            for t, o, d in w.waiting:
                self.assertNotEqual(o, d)

    def test_same_virtual_future_for_both_candidates(self):
        sc = short_scenario()
        r = Rollout(K=K_TEST, base_w=1.0, seed=2, trace=True)
        run_short(sc, r)
        by = defaultdict(dict)
        for dec, k, c, dg in r.world_trace:
            by[(dec, k)][c] = dg
        self.assertGreater(len(by), 20 * K_TEST - 1)
        for key, d in by.items():
            self.assertEqual(d[0], d[1], key)

    def test_reproducible(self):
        sc = short_scenario()
        a, b = Rollout(K=K_TEST, base_w=1.0, seed=3), Rollout(K=K_TEST, base_w=1.0, seed=3)
        _, ra = run_short(sc, a)
        _, rb = run_short(sc, b)
        self.assertEqual(ra.decisions, rb.decisions)
        self.assertEqual([x[:5] for x in a.log], [x[:5] for x in b.log])
        self.assertEqual(ra.metrics, rb.metrics)

    def test_independent_of_real_future(self):
        tau = 300.0
        base = short_scenario(seed=DEV + 31)
        other = short_scenario(seed=DEV + 32)
        past = [p for p in base.passengers if p.t < tau]
        fut = [PassengerSpec(len(past) + i, p.t, p.origin, p.dest)
               for i, p in enumerate(q for q in other.passengers if q.t >= tau)]
        alt = Scenario(base.pattern, base.rate_per_min, None, "dev", tuple(past + fut))
        d1 = [d for d in run_short(base, Rollout(K=K_TEST, base_w=1.0, seed=4))[1].decisions if d[0] < tau]
        d2 = [d for d in run_short(alt, Rollout(K=K_TEST, base_w=1.0, seed=4))[1].decisions if d[0] < tau]
        self.assertGreater(len(d1), 10)
        self.assertEqual(d1, d2)

    def test_independent_of_hidden_destinations(self):
        """tau 이후에 탑승하는 승객(대기 중 포함)의 목적지를 같은 방향 안에서 바꿔도 tau 이전 결정은 같다."""
        tau = 300.0
        sc = short_scenario(seed=DEV + 33)
        s, r1 = run_short(sc, Rollout(K=K_TEST, base_w=1.0, seed=5))
        changed, specs = 0, []
        for spec, p in zip(sc.passengers, s.pax):
            dest = spec.dest
            if p.t_board_start is None or p.t_board_start > tau:
                d = 1 if spec.dest > spec.origin else -1
                alts = [f for f in range(1, C.FLOORS + 1) if (f - spec.origin) * d > 0 and f != spec.dest]
                if alts:
                    dest, changed = alts[(spec.pid * 7) % len(alts)], changed + 1
            specs.append(PassengerSpec(spec.pid, spec.t, spec.origin, dest))
        alt = Scenario(sc.pattern, sc.rate_per_min, None, "dev", tuple(specs))
        _, r2 = run_short(alt, Rollout(K=K_TEST, base_w=1.0, seed=5))
        self.assertGreater(changed, 50)
        d1 = [d for d in r1.decisions if d[0] <= tau]
        d2 = [d for d in r2.decisions if d[0] <= tau]
        self.assertGreater(len(d1), 10)
        self.assertEqual(d1, d2)

    def test_tie_rule(self):
        probe = Probe(ETA(1.0))
        s = Simulator(short_scenario(), probe, warmup_s=0.0, measure_s=600.0)
        probe.sim = s
        s.run()
        obs = probe.obs_log[10]
        eta = ETA(1.0).assign(obs)
        other = 1 - eta

        class Fake(Rollout):
            def __init__(self, cs):
                super().__init__(K=1, base_w=1.0)
                self._cs = cs

            def costs(self, obs):
                return self._cs

        def cs(eta_cost, other_cost):
            v = [0.0, 0.0]
            v[eta], v[other] = eta_cost, other_cost
            return v
        self.assertEqual(Fake(cs(100.0, 100.0)).assign(obs), eta)
        self.assertEqual(Fake(cs(100.0, 99.7)).assign(obs), eta)     # 차이 0.3초 < 0.5 -> ETA
        self.assertEqual(Fake(cs(100.0, 90.0)).assign(obs), other)
        self.assertEqual(Fake(cs(90.0, 100.0)).assign(obs), eta)


if __name__ == "__main__":
    unittest.main()
