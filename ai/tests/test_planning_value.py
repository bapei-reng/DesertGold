import unittest

from ai import DesertGoldEnv
from ai.common import FixedAgent, MineTask
from ai.planning.agent import Agent
from ai.planning.value import _simulate, estimate_action, estimate_plans


class ValueTests(unittest.TestCase):
    def make_env(self, *, day=15, food=30, water=15, gold=0, weather=0):
        env = DesertGoldEnv()
        env.reset(20261124, open=True)
        env._g.update(day=day, pos=48, food=food, water=water, gold=gold,
                      compass=1, tent=0, arrival=False, history=[], extras=[])
        env._days = [[weather] * 4 for _ in range(36)]
        env._matrix = [[20 * (j == weather) for j in range(3)] for _ in range(3)]
        return env

    def actual_score(self, env, mine):
        state = env.get_observation()
        if mine:
            state, *_ = env.step({'action': 'mine'})
        driver = FixedAgent(count=0)
        driver.reset()
        while not state['end']:
            state, *_ = env.step(driver.select_action(state))
        return state['score'], state['end']

    def test_fixed_weather_matches_environment(self):
        for weather in range(3):
            for mine in (False, True):
                with self.subTest(weather=weather, mine=mine):
                    env = self.make_env(weather=weather)
                    state = env.get_observation()
                    estimate = estimate_action(state, 'mine' if mine else 'return', samples=5)
                    score, end = self.actual_score(env, mine)
                    self.assertEqual(estimate.mean_score, score)
                    self.assertEqual(estimate.settlement_rate, float(end == '已结算'))
                    self.assertEqual(estimate.death_rate, float(end == '给养耗尽'))
                    self.assertEqual(estimate.timeout_rate, float(end == '超时未结算'))

    def test_timeout_and_death_precedence(self):
        for food in (1, 40):
            env = self.make_env(day=35, food=food, weather=0)
            estimate = estimate_action(env.get_observation(), 'mine', samples=1)
            score, end = self.actual_score(env, True)
            self.assertEqual(estimate.mean_score, score)
            self.assertEqual(estimate.death_rate, float(end == '给养耗尽'))
            self.assertEqual(estimate.timeout_rate, float(end == '超时未结算'))

    def test_input_validation_and_reproducibility(self):
        env = self.make_env()
        state = env.get_observation()
        self.assertEqual(estimate_action(state, 'return', samples=7, seed=3),
                         estimate_action(state, 'return', samples=7, seed=3))
        for action in ('stay', ''):
            with self.assertRaises(ValueError):
                estimate_action(state, action)
        with self.assertRaises(ValueError):
            estimate_action(state, 'return', samples=0)
        state['compass'] = 0
        with self.assertRaises(ValueError):
            estimate_action(state, 'return')
        state['compass'] = 1
        state['legal']['actions'].remove('mine')
        with self.assertRaises(ValueError):
            estimate_action(state, 'mine')

    def test_sampled_path_logic_matches_game_on_real_weather(self):
        checked = 0
        for seed in range(100):
            for mine in range(4):
                task = MineTask()
                state = task.reset(seed, open=True)
                if state['end'] or (mine and 'mine' not in state['legal']['actions']):
                    continue
                # Test-only access to the actual weather lets us compare the
                # simulation and game under exactly the same conditions.
                weather = {d: row for d, row in enumerate(task.env._days)}
                score, outcome = _simulate(state, weather, mine)
                for _ in range(mine):
                    if state['end'] or 'mine' not in state['legal']['actions']:
                        break
                    state, *_ = task.step('mine')
                if not state['end']:
                    state, *_ = task.step('return')
                self.assertEqual(score, state['score'], (seed, mine))
                self.assertEqual(outcome, {'已结算': 'settled', '给养耗尽': 'death',
                                           '超时未结算': 'timeout'}[state['end']])
                checked += 1
        self.assertGreater(checked, 100)

    def test_three_mine_plans_and_policy(self):
        task = MineTask()
        state = task.reset(20261124, open=True)
        plans = estimate_plans(state, samples=50, seed=17)
        self.assertEqual(set(plans), {0, 1, 2, 3})
        self.assertEqual(plans[0], estimate_action(state, 'return', samples=50, seed=17))
        self.assertEqual(plans[1], estimate_action(state, 'mine', samples=50, seed=17))
        expected = max(plans, key=lambda count: plans[count].mean_score)
        self.assertEqual(Agent(samples=50).choose_at_mine(state), 'mine' if expected else 'return')

    def test_capacity_at_boundary(self):
        env = self.make_env(food=35, water=20)
        state = env.get_observation()
        self.assertIn('mine', state['legal']['actions'])
        # Capacity is checked before each mine and before the day's consumption.
        weather = {day: row for day, row in enumerate(env._days)}
        expected, _ = _simulate(state, weather, 3)
        for _ in range(3):
            state = env.get_observation()
            if state['end'] or 'mine' not in state['legal']['actions']:
                break
            env.step({'action': 'mine'})
        actual, _ = self.actual_score(env, False)
        self.assertEqual(expected, actual)


if __name__ == '__main__':
    unittest.main()
