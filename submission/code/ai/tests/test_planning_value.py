import unittest

from ai import DesertGoldEnv
from ai.common import FixedAgent, MineTask, route
from ai.planning.agent import Agent
from ai.planning.navigation import next_step
from ai.planning.rules import PlanningRules
from ai.planning.weather import Weather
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
            estimate_plans(state, max_mines=0, path=route(state['map']))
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

    def test_default_configuration_preserves_estimates(self):
        env = self.make_env(food=40, water=15, weather=0)
        env._matrix = [[5, 11, 4], [4, 14, 2], [13, 4, 3]]
        state = env.get_observation()
        values = estimate_plans(state, samples=128, seed=17)
        self.assertEqual([(v.mean_score, v.death_rate) for v in values.values()],
                         [(1000.0, 0.0), (5500.0, 0.0),
                          (3953.125, 0.265625), (-2609.375, 0.65625)])
        self.assertEqual(values, estimate_plans(state, samples=128, seed=17,
                                                rules=PlanningRules()))

    def test_configured_prices_deadline_and_refill(self):
        env = self.make_env(food=40, water=10, gold=100, weather=0)
        env._g['tent'] = 1
        state = env.get_observation()
        weather = dict(enumerate(env._days))
        refill = PlanningRules(load_limit=None)
        without = PlanningRules(load_limit=None, allow_refill=False)
        self.assertEqual(_simulate(state, weather, 0, rules=without), (-10000, 'death'))
        self.assertEqual(_simulate(state, weather, 0, rules=refill), (11000, 'settled'))
        higher = PlanningRules(load_limit=None, base_gold_price=200)
        self.assertEqual(_simulate(state, weather, 0, rules=higher), (21000, 'settled'))
        short = PlanningRules(load_limit=None, deadline=15, timeout_score=-42)
        self.assertEqual(_simulate(state, weather, 0, rules=short), (-42, 'timeout'))

    def test_config_validation_and_public_input_contract(self):
        for args in ({'deadline': 0}, {'load_limit': -1}, {'water_consumption': (1, 2)},
                     {'allow_refill': 1}, {'food_consumption': (1, -1, 1)}):
            with self.assertRaises(ValueError):
                PlanningRules(**args)
        env = self.make_env()
        state = env.get_observation()
        agent = Agent(samples=5, rules=PlanningRules(allow_refill=False))
        self.assertIn(agent.choose_at_mine(state), ('mine', 'return'))
        with self.assertRaises(ValueError):
            estimate_plans(state, samples=1, path=(0, 48))

    def test_agent_respects_configured_refill_policy(self):
        env = self.make_env()
        env._g.update(day=15, pos=45, arrival=True, water=5)
        state = env.get_observation()
        self.assertEqual(Agent(samples=1).select_action(state), {'action': 'refill'})
        no_refill = Agent(samples=1, rules=PlanningRules(allow_refill=False))
        no_refill.reset()
        self.assertEqual(no_refill.select_action(state)['action'], 'move')

    def test_compass_free_rollouts_match_environment(self):
        for seed in range(40):
            for mine_count in range(4):
                env = DesertGoldEnv()
                env.reset(seed, open=True)
                env._g.update(day=15, pos=48, food=30, water=15, gold=0,
                              tent=0, compass=0, history=[], extras=[])
                state = env.get_observation()
                weather = dict(enumerate(env._days))
                drifts = dict(enumerate(env._drifts))
                expected, outcome = _simulate(state, weather, mine_count, drifts=drifts)
                for _ in range(mine_count):
                    if state['end'] or 'mine' not in state['legal']['actions']:
                        break
                    state, *_ = env.step({'action': 'mine'})
                while not state['end']:
                    if 'refill' in state['legal']['actions']:
                        action = {'action': 'refill'}
                    elif state['pos'] == 0:
                        action = {'action': 'settle'}
                    else:
                        action = {'action': 'move', 'target': next_step(tuple(state['map']), state['pos'], 0)}
                    state, *_ = env.step(action)
                self.assertEqual(expected, state['score'], (seed, mine_count))
                self.assertEqual(outcome, {'已结算': 'settled', '给养耗尽': 'death',
                                           '超时未结算': 'timeout'}[state['end']])

    def test_compass_free_agent_replans_off_fixed_route(self):
        env = self.make_env()
        env._g.update(day=15, pos=48, compass=0)
        state = env.get_observation()
        self.assertIn(Agent(samples=8).choose_at_mine(state), ('mine', 'return'))
        env._g['pos'] = 4
        agent = Agent(samples=8)
        agent.reset()
        self.assertIn(agent.select_action(env.get_observation())['target'], env.get_legal_actions()['moves'])

    def test_custom_weather_model_and_reset(self):
        class Forecast:
            def __init__(self):
                self.resets = 0
                self.calls = 0

            def reset(self):
                self.resets += 1

            def predict(self, state, horizon=1):
                self.calls += 1
                return Weather().predict(state, horizon)

        model = Forecast()
        agent = Agent(samples=2, weather_model=model)
        agent.reset()
        state = self.make_env().get_observation()
        self.assertIn(agent.choose_at_mine(state), ('mine', 'return'))
        self.assertEqual((model.resets, model.calls), (1, 1))
        del state['matrix']
        with self.assertRaisesRegex(ValueError, 'matrix'):
            agent.choose_at_mine(state)


if __name__ == '__main__':
    unittest.main()
