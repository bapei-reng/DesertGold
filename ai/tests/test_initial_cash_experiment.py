import unittest

from ai.planning.initial_cash_experiment import NoSupplyAgent, UnlimitedLoadEnv, plain_route, play
from ai import DesertGoldEnv


class InitialCashExperimentTests(unittest.TestCase):
    def test_money_cannot_override_carrying_limit(self):
        for budget in (1000, 1025, 2000):
            agent = NoSupplyAgent(budget, unlimited_load=False)
            self.assertEqual(agent.pack, (('tent', 1), ('compass', 1),
                                          ('food', 14), ('water', 14)))
            self.assertLessEqual(500 + 10 * agent.pack[2][1] + 25 * agent.pack[3][1], 1000)

    def test_plain_route_ignores_oasis_labels(self):
        state = DesertGoldEnv().reset(20261124, open=True)
        board = state['map']
        bare = ['sand' if kind in ('oasis', 'village') else kind for kind in board]
        self.assertEqual(plain_route(tuple(board)), plain_route(tuple(bare)))

    def test_money_comparison_for_same_weather(self):
        for seed in range(5):
            low = play(1000, seed, samples=10, unlimited_load=False)
            high = play(2000, seed, samples=10, unlimited_load=False)
            self.assertEqual(low, high)
            self.assertEqual(low['score'], -10000)

    def test_unlimited_load_purchases_and_mining(self):
        env = UnlimitedLoadEnv()
        env.reset(0, open=True)
        env._g['money'] = 2000
        for item, count in [('tent', 1), ('compass', 1), ('food', 35), ('water', 35)]:
            state, *_ = env.step({'action': 'buy', 'item': item, 'count': count})
        self.assertEqual(state['load'], 1725)
        self.assertGreater(state['legal']['buy']['water'], 0)
        state, *_ = env.step({'action': 'begin'})
        env._g['pos'] = 48
        state = env.get_observation()
        self.assertIn('mine', state['legal']['actions'])
        state, *_ = env.step({'action': 'mine'})
        self.assertEqual(state['gold'], 50)


if __name__ == '__main__':
    unittest.main()
