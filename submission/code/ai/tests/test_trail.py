import json
import shutil
import tempfile
import unittest
from pathlib import Path

from ai.env import DesertGoldEnv
from ai.evaluate import play
from ai.reinforcement.trail import Trail, FEATURES, distance
from ai.reinforcement.trail_train import train


@unittest.skipUnless(shutil.which("g++"), "Requires C++17")
class TrailTests(unittest.TestCase):
    def test_no_peeking_or_blending(self):
        agent = Trail(dict(zip(FEATURES, [-2, .7, 0, 0, .3, .1, .1, .1])))
        weights = agent.state_dict()
        stages = set()

        def observe(step, s, action, nxt, *rest):
            self.assertNotIn("seed", s)
            if agent.decision:
                dec = agent.decision
                stages.add(dec["stage"])
                dot = sum(w*x for w, x in zip(weights.values(), dec["x"]))
                self.assertAlmostEqual(dot, dec["q"])
                self.assertAlmostEqual(dot, dec["best"])
                self.assertFalse(dec["explore"])
                if dec["alternative"] is not None:
                    self.assertGreaterEqual(dec["q"], dec["alternative"])

        for seed in range(20):
            row = play(agent, seed, observer=observe)
            if agent.retreat:
                self.assertGreaterEqual(distance(agent.retreat["pos"]), 7)
            self.assertTrue(agent.reached or agent.retreat or row["score"] < 0)
        self.assertEqual(weights, agent.state_dict())
        self.assertEqual(stages, {"pack","out","village","mine","home"})
        agent.reset()
        with self.assertRaises(ValueError):
            agent.select_action(DesertGoldEnv().reset(1, open=False))

    def test_balanced_economy_matches_environment(self):
        model = dict(zip(FEATURES, [-2, .7, 0, 0, .3, .1, .1, .1]))
        agent = Trail(model, rules="balanced")
        env = DesertGoldEnv()
        with self.assertRaisesRegex(ValueError, "same economy"):
            agent.select_action(env.reset(1, open=True))
        for seed in (1, 20261124, 666666):
            play(agent, seed, rules="balanced")
        self.assertEqual(model, agent.state_dict())

    def test_zero_init_and_exact_resume(self):
        self.assertFalse(any(Trail(None).weights))
        cfg = dict(seed=17, updates=75, epsilon=.1, lr=.08, penalty=1.25, visit=.35,
                   gold=.08, games=2, every=75)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            train(root/"a", cfg, stop_after=1)
            initial = json.loads((root/"a"/"latest.json").read_text())
            self.assertEqual(initial["step"], 1)
            train(root/"a", cfg, resume=True)
            train(root/"b", cfg)
            def read(run):
                path = root/run
                checkpoint = json.loads((path/"latest.json").read_text())
                logs = [json.loads(x) for x in (path/"updates.jsonl").read_text().splitlines()]
                self.assertEqual([x["step"] for x in logs], list(range(1, 76)))
                return (checkpoint["state"]["model"],checkpoint["python_rng"],
                        checkpoint["state"]["sampler"], [r["td"] for r in logs])
            self.assertEqual(read("a"), read("b"))
            self.assertTrue(any(read("a")[0].values()))
