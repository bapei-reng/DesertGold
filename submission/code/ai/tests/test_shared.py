import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai import DesertGoldEnv
from ai.common import CashAgent, FixedAgent, MineTask, options, route
from ai.compare import compare
from ai.contracts import legal_actions, validate_forecast
from ai.evaluate import play, summarize
from ai.godot import GodotEnv
from ai.splits import SPLITS
from ai.tracking import Run

DEMO = 20261124


class Rules(unittest.TestCase):
    def setUp(self):
        self.env = DesertGoldEnv()
        self.env.reset(DEMO, open=True)

    def test_example_and_visibility(self):
        s = self.env.get_observation()
        self.assertEqual([i for i, v in enumerate(s["map"]) if v == "oasis"], [3, 10, 45])
        self.assertEqual(s["map"].index("village"), 1)
        self.assertEqual(s["initial"], [0, 0, 0, 1])
        self.assertEqual(s["matrix"], [[5, 11, 4], [4, 14, 2], [13, 4, 3]])
        self.assertFalse({"seed", "days", "drifts"} & s.keys())
        hidden = self.env.reset(DEMO, open=False)
        self.assertFalse({"seed", "days", "drifts", "initial", "matrix"} & hidden.keys())
        self.assertEqual(s["map"], hidden["map"])

    def test_invalid_actions_do_not_mutate(self):
        s = self.env.get_observation()
        for a in [dict(action="mine"), dict(action="begin"), dict(action="settle"),
                  dict(action="move", target=1), dict(action="reset"),
                  dict(action="buy", item="water", count=True),
                  dict(action="buy", item="water", count=26)]:
            with self.assertRaises(ValueError):
                self.env.step(a)
            self.assertEqual(s, self.env.get_observation())

    def test_snapshot_is_detached(self):
        for k in ["food", "water"]:
            self.env.step(dict(action="buy", item=k))
        s, reward, done, info = self.env.step(dict(action="begin"))
        self.assertEqual((reward, done, info["day_delta"], info["span"]), (0, False, 1, 0))
        expected = self.env.get_observation()
        s["history"][0]["extra"].clear()
        s["matrix"][0][0] = 0
        s["legal"]["moves"].clear()
        s["map"].clear()
        self.assertEqual(expected, self.env.get_observation())
        s, reward, done, _ = self.env.step(dict(action="settle"))
        self.assertEqual((s["seed"], reward, done, legal_actions(s)), (DEMO, 965, True, []))
        with self.assertRaises(ValueError):
            self.env.step(dict(action="settle"))

    def test_balanced_purchase_uses_separate_price_and_weight(self):
        original = self.env.get_observation()
        s = self.env.reset(DEMO, open=True, rules="balanced")
        self.assertEqual((s["rules"], s["money"], s["map"]), ("balanced", 1100, original["map"]))
        for item, count in (("tent", 1), ("compass", 1), ("food", 40), ("water", 16)):
            s, *_ = self.env.step(dict(action="buy", item=item, count=count))
        self.assertEqual((s["money"], s["load"], s["legal"]["buy"]["water"]), (90, 980, 0))
        self.env.step(dict(action="begin"))
        s, *_ = self.env.step(dict(action="move", target=1))
        cash, load = s["money"], s["load"]
        s, *_ = self.env.step(dict(action="buy", item="water"))
        self.assertEqual((s["money"], s["load"]), (cash - 50, load + 25))
        self.assertEqual(self.env.reset(DEMO, open=True), original)

    def test_pass_charges_once(self):
        self.env._g.update(day=7, pos=45, food=20, water=12, compass=1)
        self.env._days[7][3] = 1
        s, r, done, info = self.env.step(dict(action="move", target=46))
        self.assertEqual((s["day"], s["food"], s["water"], info["span"]), (9, 19, 9, 2))
        self.assertEqual((r, done), (0, False))

    def test_drift_uses_target_and_charges_landing(self):
        self.env._g.update(day=1, pos=3, food=20, water=12)
        self.env._days[1][:2] = [1, 2]
        self.env._drifts[1] = 0.99  # Target 4, land back at 3 in hot weather.
        s, *_ = self.env.step(dict(action="move", target=4))
        self.assertEqual((s["pos"], s["food"], s["water"]), (3, 19, 9))

    def test_oasis_and_timeout_priority(self):
        self.env._g.update(day=1, pos=2, food=20, water=10, compass=1)
        s, *_ = self.env.step(dict(action="move", target=3))
        s, _, _, info = self.env.step(dict(action="refill"))
        self.assertEqual((s["water"], info["day_delta"]), (25, 0))
        self.env.step(dict(action="stay"))
        self.assertNotIn("refill", self.env.get_legal_actions()["actions"])
        self.env._g.update(day=35, pos=2, water=1)
        s, r, done, _ = self.env.step(dict(action="move", target=3))
        self.assertEqual((s["pos"], r, done, legal_actions(s)), (3, -10000, True, []))

    def test_village_cost_and_mining_capacity(self):
        g = self.env._g
        g.update(day=1, pos=1, water=5)
        s, *_ = self.env.step(dict(action="buy", item="food", count=3))
        self.assertEqual(s["money"], 940)
        self.assertNotIn("tent", s["legal"]["buy"])
        g.update(pos=48, water=20, food=46)
        with self.assertRaises(ValueError):
            self.env.step(dict(action="mine"))
        g["food"] = 45
        self.env._days[1][3] = 1
        s, *_ = self.env.step(dict(action="mine"))
        self.assertEqual((s["gold"], s["food"], s["water"]), (50, 43, 14))

    def test_deadline_requires_explicit_settlement(self):
        for day, expected in [(34, 2000), (35, 0)]:
            self.env.reset(0)
            self.env._g.update(day=day, pos=1, food=10, water=10, compass=1, gold=50, money=0)
            s, r, done, _ = self.env.step(dict(action="move", target=0))
            self.assertEqual(done, day == 35)
            if not done:
                s, r, done, _ = self.env.step(dict(action="settle"))
            self.assertEqual((s["day"], r, done), (35, expected, True))


class Interfaces(unittest.TestCase):
    def test_route(self):
        s = DesertGoldEnv().reset(DEMO)
        path = route(s["map"])
        self.assertEqual(path, (0, 1, 2, 3, 10, 17, 24, 31, 38, 45, 46, 47, 48))
        self.assertEqual(sum(1 + (s["map"][x] == "pass") for x in path[1:]), 14)

    def test_macro_matches_full_games(self):
        task = MineTask()
        for seed in [DEMO, *range(100)]:
            count = seed % 7
            s = task.reset(seed, open=bool(seed % 2))
            while not s["end"]:
                choice = "mine" if s["gold"] < 50 * count and "mine" in options(s) else "return"
                s, *_ = task.step(choice)
            row = play(FixedAgent(count), seed, open=bool(seed % 2))
            for key in ("day", "score", "end"):
                self.assertEqual(s[key], row[key], (key, seed))

    def test_failure_before_mine_is_counted(self):
        task = MineTask()
        s = task.reset(1)
        self.assertEqual((s["score"], options(s)), (-10000, ()))
        with self.assertRaises(ValueError):
            task.step("return")
        report = summarize([play(FixedAgent(), 1), play(FixedAgent(), DEMO)])
        self.assertEqual(report["mine_count"], 1)
        self.assertEqual(report["mean_score"], 250)
        self.assertEqual(report["gold_rate"], 0.5)

    def test_split_boundaries_and_pairing(self):
        self.assertEqual([len(SPLITS[k]) for k in ("train", "validation", "test", "demo")],
                         [1000000, 1000, 5000, 1])
        ranges = sorted(SPLITS.values(), key=lambda r: r.start)
        self.assertTrue(all(a.stop <= b.start for a, b in zip(ranges, ranges[1:])))
        with self.assertRaises(ValueError):
            compare({("test", True, 0): 1}, {("test", False, 0): 2})
        self.assertEqual(compare({1: 3, 2: 1}, {2: 3, 1: 5})["mean_a_minus_b"], -2)

    def test_weather_contract(self):
        validate_forecast([[0.2, 0.1, 0.7]] * 4)
        for rows in [[[1, 0, 0]] * 3, [[10, 8, 2]] * 4, [[-1, 1, 1]] * 4]:
            with self.assertRaises(ValueError):
                validate_forecast(rows)

    def test_live_adapter_without_socket(self):
        class FakeClient:
            def __init__(self):
                self.env = DesertGoldEnv()

            def act(self, action, **params):
                if action == "reset":
                    return self.env.reset(**params)
                if action == "state":
                    return self.env.get_observation()
                return self.env.step(dict(action=action, **params))[0]

        live = GodotEnv(FakeClient())
        agent = CashAgent()
        s = live.reset(DEMO, open=True)
        with self.assertRaises(ValueError):
            live.step(dict(action="reset"))
        while not s["end"]:
            s, *_ = live.step(agent.select_action(s))
        self.assertEqual(live.get_score(), 965)


class Recovery(unittest.TestCase):
    def test_log_checkpoint_restore_and_continue(self):
        task = MineTask()
        task.reset(DEMO)
        expected = task.step("mine")[0]

        def snapshot():
            return dict(model=[1], optimizer={}, sampler=task.state_dict())

        with tempfile.TemporaryDirectory() as folder:
            with Run(folder, 3) as run:
                run.update(loss=-1.2, lr=0.01, seconds=0.01, episode=1, snapshot=snapshot)
                self.assertEqual(run.saved_step, 1)
                log = Path(folder) / "updates.jsonl"
                self.assertEqual(json.loads(log.read_text())["step"], 1)
                first = run.path.read_bytes()
                with patch("ai.tracking.os.replace", side_effect=OSError):
                    with self.assertRaises(OSError):
                        run.save(snapshot)
                self.assertEqual(first, run.path.read_bytes())
            expected_draw = random.random()
            task = MineTask()
            with Run(folder, 3, resume=True) as run:
                self.assertEqual(random.random(), expected_draw)
                self.assertEqual(task.load_state_dict(run.restored["sampler"]), expected)
                task.step("mine")
                with patch("ai.tracking.time.monotonic", return_value=run._last_save + 1801):
                    run.update(loss=0.5, lr=0.01, seconds=0.02, episode=1, snapshot=snapshot)
                self.assertEqual(run.saved_step, 2)
                task.step("return")
                run.update(loss=0, lr=0.01, seconds=0.01, episode=1, snapshot=snapshot)
                self.assertEqual(json.loads(run.path.read_text())["step"], 3)
