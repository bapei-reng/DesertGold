import unittest

from ai import DesertGoldEnv
from ai.planning.agent import Agent
from ai.planning.navigation import next_step
from ai.planning.rules import PlanningRules
from ai.planning.value import _simulate, estimate_plans
from ai.common import route


class BalancedPlannerTests(unittest.TestCase):
    def test_auto_selects_balanced_weights(self):
        env = DesertGoldEnv()
        env.reset(20261124, open=True, rules='balanced')
        env._g.update(day=15, pos=48, food=30, water=15, gold=50,
                      tent=1, compass=1, history=[], extras=[])
        state = env.get_observation()
        rules = PlanningRules(tent_weight=140, compass_weight=40)
        plans = estimate_plans(state, samples=32, seed=17, rules=rules)
        expected = 'mine' if max(plans, key=lambda count: plans[count].mean_score) else 'return'
        self.assertEqual(Agent(samples=32).choose_at_mine(state), expected)

    def test_balanced_return_matches_actual_game(self):
        rules = PlanningRules(tent_weight=140, compass_weight=40)
        checked = 0
        for seed in range(40):
            for tent in (0, 1):
                for compass in (0, 1):
                    for mines in range(4):
                        env = DesertGoldEnv()
                        env.reset(seed, open=True, rules='balanced')
                        env._g.update(day=15, pos=48, food=30, water=15, gold=50,
                                      tent=tent, compass=compass, history=[], extras=[])
                        state = env.get_observation()
                        weather, drifts = dict(enumerate(env._days)), dict(enumerate(env._drifts))
                        expected, outcome = _simulate(state, weather, mines, rules=rules,
                                                       drifts=None if compass else drifts)
                        for _ in range(mines):
                            if state['end'] or 'mine' not in state['legal']['actions']:
                                break
                            state, *_ = env.step({'action': 'mine'})
                        while not state['end']:
                            if 'refill' in state['legal']['actions']:
                                action = {'action': 'refill'}
                            elif state['pos'] == 0:
                                action = {'action': 'settle'}
                            elif compass:
                                path = route(state['map'])
                                action = {'action': 'move', 'target': path[path.index(state['pos']) - 1]}
                            else:
                                action = {'action': 'move', 'target': next_step(tuple(state['map']), state['pos'], 0)}
                            state, *_ = env.step(action)
                        self.assertEqual(expected, state['score'], (seed, tent, compass, mines))
                        self.assertEqual(outcome, {'已结算': 'settled', '给养耗尽': 'death',
                                                   '超时未结算': 'timeout'}[state['end']])
                        checked += 1
        self.assertEqual(checked, 640)


if __name__ == '__main__':
    unittest.main()
