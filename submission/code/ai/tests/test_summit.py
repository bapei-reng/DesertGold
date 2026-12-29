import shutil
import unittest

from ai.env import DesertGoldEnv
from ai.evaluate import play
from ai.reinforcement.qlearning import LinearQ
from ai.reinforcement.summit import Summit, level


@unittest.skipUnless(shutil.which("g++"), "Summit requires g++")
class SummitTests(unittest.TestCase):
    def test_frozen_and_reproducible(self):
        agent = Summit(LinearQ("supply"))
        before = agent.model.state_dict()
        for seed in (1, 0, 5, 6, 9):
            trips = []
            for _ in range(2):
                actions = []
                def track(step, s, a, nxt, *rest):
                    actions.append(a)
                    self.assertNotIn("seed", s)
                    if a["action"] == "settle":
                        self.assertEqual(s["pos"], 0)
                row = play(agent, seed, observer=track)
                self.assertTrue(any(a["action"] == "move" for a in actions))
                if agent.retreat:
                    self.assertGreaterEqual(level(agent.retreat["pos"]), 7)
                    self.assertFalse(row["reached_mine"])
                if row["end"] == "已结算":
                    self.assertTrue(row["reached_mine"] or agent.retreat)
                trips.append((actions, row["score"]))
            self.assertEqual(*trips)
        self.assertEqual(before, agent.model.state_dict())

    def test_single_village_budget(self):
        plans = []
        agent = Summit(LinearQ("supply"), records=plans)
        purchases = []
        def track(step, s, a, nxt, *rest):
            if s["day"] and a["action"] == "buy":
                self.assertEqual(s["map"][s["pos"]], "village")
                purchases.append((s["day"], s["pos"], s["money"] - nxt["money"]))
        play(agent, 1, observer=track)
        self.assertEqual(len({(day, pos) for day, pos, cost in purchases}), 1)
        self.assertLessEqual(sum(p[2] for p in purchases), plans[0]["budget"])

    def test_public_weather_and_model_required(self):
        with self.assertRaises(ValueError):
            Summit(LinearQ("basic"))
        with self.assertRaises(ValueError):
            Summit(LinearQ("supply"), budgets=(700,))
        agent = Summit(LinearQ("supply"))
        with self.assertRaises(ValueError):
            agent.select_action(DesertGoldEnv().reset(1, open=False))
