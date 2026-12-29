import unittest
from ai.env import DesertGoldEnv
from ai.evaluate import play
from ai.reinforcement.ranger import Ranger, forecast
from ai.reinforcement.qlearning import LinearQ


class RangerTests(unittest.TestCase):
    def test_forecast_day_and_landing(self):
        # Segment 48 -> 47 -> 46. Both entries take two days each.
        s = DesertGoldEnv().reset(1, open=True)
        s.update(day=29, pos=48, food=8, water=5, gold=50, money=0,
                 weather=1, compass=1, matrix=[[20,0,0]]*3)
        reward, live = forecast(s, (46,47,48), 0)
        self.assertEqual(live, 1)
        self.assertAlmostEqual(reward, .30)
        self.assertEqual(forecast(dict(s,water=4), (46,47,48), 0), (-1.,0.))
        self.assertEqual(forecast(s, (46,47,48), 1), (-1.,0.))

    def test_refill_requires_surviving_landing(self):
        s = DesertGoldEnv().reset(1, open=True)
        s.update(day=20, pos=48, food=8, water=2, gold=50, money=0,
                 weather=0, compass=1, matrix=[[20,0,0]]*3)
        s["map"][47] = "oasis"
        self.assertEqual(forecast(s, (46,47,48), 0)[1], 1)
        self.assertEqual(forecast(dict(s,water=1), (46,47,48), 0)[1], 0)

    def test_mandatory_departure_and_frozen_model(self):
        agent = Ranger(LinearQ("supply"))
        before = agent.model.state_dict()
        for seed in range(100):
            positions = []
            def track(i,s,a,nxt,*rest):
                positions.append(nxt["pos"])
            row = play(agent,seed,observer=track)
            self.assertTrue(any(positions))
            if agent.retreat:
                pos = agent.retreat[2]
                self.assertGreaterEqual(pos//7+pos%7, 7)
            if row["end"] == "已结算":
                self.assertTrue(row["reached_mine"] or agent.retreat)
        self.assertEqual(agent.model.state_dict(),before)
        with self.assertRaises(ValueError):
            Ranger(LinearQ("supply"),progress=6)
