import unittest

from ai.env import NEAR, UNITS
from ai.evaluate import play
from ai.reinforcement.qlearning import LinearQ
from ai.reinforcement.voyager import PATHS, Voyager, escape_paths


class VoyageTests(unittest.TestCase):
    def test_simple_admissible_routes(self):
        self.assertEqual({len(p)-1 for p in PATHS}, {12, 14, 16})
        for path in PATHS:
            self.assertEqual((path[0],path[-1]), (0,48))
            self.assertEqual(len(set(path)), len(path))
            self.assertTrue(all(b in NEAR[a] for a,b in zip(path,path[1:])))
        self.assertTrue(all(48 not in p and p[-1]==0 for p in escape_paths(38)))

    def test_actual_departures_and_strict_control(self):
        packs = set()
        for threshold in (0, .10):
            agent = Voyager(LinearQ("supply"), threshold=threshold)
            for seed in range(120):
                moves = []
                def track(step,before,action,after,*rest):
                    if action["action"] == "move":
                        moves.append(after["pos"])
                game = play(agent,seed,observer=track)
                self.assertTrue(any(moves))
                if game["end"] == "已结算":
                    self.assertTrue(game["reached_mine"] or agent.retreat)
                    self.assertEqual(moves[-1],0)
                if agent.retreat:
                    pos = agent.retreat[2]
                    self.assertGreaterEqual(pos//7+pos%7,7)
                    self.assertLess(agent.retreat[-1],threshold)
                pack = tuple(getattr(agent.plan,k) for k in UNITS)
                packs.add(pack)
                self.assertLessEqual(sum(q*u for q,u in zip(pack,UNITS.values())),1000)
        self.assertGreater(len(packs),10)
