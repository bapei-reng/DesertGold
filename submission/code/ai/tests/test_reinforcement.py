import csv
import io
import json
import random
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from ai.common import MINE, RETURN, MineTask
from ai.evaluate import make_agent, play
from ai.reinforcement.agent import Agent
from ai.reinforcement.features import FEATURE_SETS, extract
from ai.reinforcement.qlearning import LinearQ
from ai.reinforcement.train import Config, train


class ApproximateQTests(unittest.TestCase):
    def setUp(self):
        self.task = MineTask()
        self.s = self.task.reset(20261124)

    def test_features_use_only_observations(self):
        s = self.s
        visible = ("food", "water", "load", "map", "weather", "history", "tent", "gold", "day",
                   "compass", "matrix", "pos")
        restricted = {k: s[k] for k in visible}
        previous = set()
        for group in FEATURE_SETS:
            x = extract(restricted, MINE, group)
            self.assertEqual(x, extract(s, MINE, group))
            self.assertTrue(previous < x.keys())
            self.assertTrue(all(-1 <= v <= 1 for v in x.values()))
            previous = set(x)
        # The first oasis on the way home is 3 moves away, but takes 5 days.
        now = extract(s, RETURN, "risk")
        self.assertEqual(now["first_leg"], 3 / 12)
        self.assertEqual(now["slack"], 1)
        mined = extract(s, MINE, "risk")
        self.assertAlmostEqual(mined["slack"], 5 / 6)
        self.assertEqual(mined["sale_value"], 4500 / 12500)
        thirsty = dict(s, water=6, weather=1)
        self.assertEqual(extract(thirsty, MINE, "risk")["instant_fail"], 1)
        self.assertEqual(extract(thirsty, RETURN, "risk")["instant_fail"], 0)

    def test_supply_budget_and_information(self):
        from ai.reinforcement.supply import feasible, enough
        self.assertAlmostEqual(enough(3, 1, .5), .5)
        self.assertEqual(feasible(3, 0, .5, 1.), 0)
        self.assertAlmostEqual(feasible(3, 0, .5, 0.), .25)
        self.assertEqual(extract(dict(self.s, food=12), RETURN, "supply")["p_food"], 0.)
        self.assertEqual(extract(dict(self.s, water=3), RETURN, "supply")["p_water"], 0.)
        self.assertEqual(extract(self.s, RETURN, "supply"),
                         extract(dict(self.s, seed=42), RETURN, "supply"))
        with self.assertRaises(ValueError):
            extract(dict(self.s, matrix=None), RETURN, "supply")

    def test_expedition_uses_shortest_routes_and_no_free_cash(self):
        from ai.reinforcement.expedition import Expedition, PATHS
        from ai.common import route
        from ai.env import NEAR
        for path in PATHS:
            self.assertEqual((path[0], path[-1], len(path)), (0, 48, 13))
            self.assertTrue(all(b in NEAR[a] for a, b in zip(path, path[1:])))
        self.assertIn(route(self.s["map"]), PATHS)
        decisions = []
        model = LinearQ("supply")
        policy = Expedition(model, departures=decisions)
        control = Expedition(model, reroute=False, gate=False)
        for seed in range(20):
            self.assertEqual(play(control, seed)["score"], play(Agent(model), seed)["score"])
            game = play(policy, seed)
            if policy.declined:
                self.assertEqual((game["score"], game["day"], game["end"]), (0, 1, "已结算"))
        self.assertTrue(any(d["declined"] for d in decisions))
        self.assertTrue(any(not d["declined"] for d in decisions))

    def test_td_target_and_action_specific_weights(self):
        model = LinearQ("basic")
        model.weights[RETURN]["bias"] = 0.5
        after, reward, done, _ = self.task.step(MINE)
        delta = model.update(self.s, MINE, reward, after, done, lr=0.1, gamma=0.9)
        self.assertAlmostEqual(delta, 0.45)
        self.assertAlmostEqual(model.weights[MINE]["bias"], 0.045)
        self.assertAlmostEqual(model.weights[MINE]["water"], 0.045 * self.s["water"] / 25)
        self.assertEqual(model.weights[RETURN], {"bias": 0.5})
        delta = model.update(after, RETURN, -10000, {}, True, lr=0.1)
        self.assertAlmostEqual(delta, -1.5)
        self.assertAlmostEqual(model.weights[RETURN]["bias"], 0.35)

    def test_action_mask_and_frozen_policy(self):
        model = LinearQ()
        model.weights[MINE]["bias"] = 1
        agent = Agent(model)
        model.weights[MINE]["bias"] = -1
        rng = random.getstate()
        self.assertEqual(agent.choose_at_mine(self.s), MINE)
        self.assertEqual(rng, random.getstate())
        forced = dict(self.s, legal={"actions": ["stay"]})
        self.assertEqual(agent.choose_at_mine(forced), RETURN)
        with self.assertRaises(ValueError):
            model.choose(dict(self.s, end="已结算"))

    def test_short_run_and_exact_restart(self):
        cfg = Config(updates=80, validate_every=40, validation_games=10)
        with tempfile.TemporaryDirectory() as temp, redirect_stdout(io.StringIO()):
            full, split = Path(temp) / "full", Path(temp) / "split"
            train(full, cfg)
            train(split, cfg, stop_after=1)
            checkpoint = split / "latest.json"
            first = json.loads(checkpoint.read_text(encoding="utf-8"))
            self.assertEqual(first["step"], 1)
            self.assertEqual(len(first["state"]["sampler"]["task"]["choices"]), 1)
            train(split, cfg, resume=True, stop_after=45)
            train(split, cfg, resume=True)
            a = json.loads((full / "latest.json").read_text(encoding="utf-8"))
            b = json.loads(checkpoint.read_text(encoding="utf-8"))
            for key in ("model", "sampler", "optimizer"):
                self.assertEqual(a["state"][key], b["state"][key])
            self.assertEqual(a["python_rng"], b["python_rng"])
            self.assertEqual(a["state"]["best"]["model"], b["state"]["best"]["model"])
            rows = (split / "updates.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual([json.loads(r)["step"] for r in rows], list(range(1, 81)))
            with (split / "validation.csv").open(encoding="utf-8-sig") as f:
                self.assertEqual([int(r["step"]) for r in csv.DictReader(f)], [40, 80])
            agent = make_agent("a", split / "best.json")
            self.assertEqual(play(agent, 4)["score"], play(agent, 4)["score"])
            with self.assertRaises(FileExistsError):
                train(split, cfg)
            with self.assertRaises(ValueError):
                train(split, Config(features="basic", updates=80), resume=True)
