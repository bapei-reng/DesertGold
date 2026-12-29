import copy
import unittest

from ai import DesertGoldEnv
from ai.env import NEAR
from ai.planning.joint import (candidate_paths, choose_joint_plan,
                               remaining_actions, simulate_joint)
from ai.planning.joint_agent import JointAgent
from ai.planning.navigation import shortest_path
from ai.planning.rules import PlanningRules

OUTCOMES = {'已结算': 'settled', '给养耗尽': 'death', '超时未结算': 'timeout'}


class JointPlanningTests(unittest.TestCase):
    def test_candidate_paths_are_simple_public_routes(self):
        env = DesertGoldEnv()
        state = env.reset(0, open=True, rules='balanced')
        terrain = tuple(state['map'])
        rules = PlanningRules.balanced()
        paths = candidate_paths(terrain, rules)
        direct = shortest_path(terrain, 0, 48, rules.pass_days)
        self.assertIn(direct, [path for path, _ in paths])
        for path, days in paths:
            self.assertEqual(path[0], 0)
            self.assertEqual(path[-1], 48)
            self.assertEqual(len(set(path)), len(path))
            self.assertLessEqual(days, (rules.deadline - 1) // 2)
            for first, second in zip(path, path[1:]):
                self.assertIn(second, NEAR[first])

    def test_choose_only_accepts_public_day_zero_inputs(self):
        env = DesertGoldEnv()
        state = env.reset(0, open=True, rules='balanced')
        before = copy.deepcopy(state)
        rules = PlanningRules.balanced()
        plan = choose_joint_plan(state, rules=rules, pre_samples=2, samples=4,
                                 top=4, seed=17)
        self.assertIsNotNone(plan)
        self.assertEqual(state, before)
        bad = copy.deepcopy(state)
        bad['day'] = 1
        with self.assertRaises(ValueError):
            choose_joint_plan(bad, rules=rules, pre_samples=2, samples=4, top=4)
        bad = copy.deepcopy(state)
        del bad['matrix']
        with self.assertRaises(ValueError):
            choose_joint_plan(bad, rules=rules, pre_samples=2, samples=4, top=4)
        bad = copy.deepcopy(state)
        bad['matrix'] = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]
        with self.assertRaises(ValueError):
            choose_joint_plan(bad, rules=rules, pre_samples=2, samples=4, top=4)

    def test_choose_is_reproducible_and_does_not_mutate_state(self):
        env = DesertGoldEnv()
        state = env.reset(0, open=True, rules='balanced')
        before = copy.deepcopy(state)
        rules = PlanningRules.balanced()
        first = choose_joint_plan(state, rules=rules, pre_samples=2, samples=4,
                                  top=8, seed=17)
        second = choose_joint_plan(state, rules=rules, pre_samples=2, samples=4,
                                   top=8, seed=17)
        self.assertEqual(first, second)
        self.assertEqual(state, before)

    def test_joint_agent_matches_simulator(self):
        rules = PlanningRules.balanced()
        checked = 0
        for seed in range(8):
            env = DesertGoldEnv()
            state = env.reset(seed, open=True, rules='balanced')
            terrain, budget = tuple(state['map']), state['money']
            agent = JointAgent(samples=8, max_mines=6, seed=17, pre_samples=4, top=8)
            agent.reset()
            for _ in range(300):
                if state['end']:
                    break
                action = agent.select_action(state)
                state, _, done, _ = env.step(action)
                if done:
                    break
            self.assertTrue(state['end'])
            if agent.plan is None:
                continue
            simulated = simulate_joint(terrain, env._days, agent.plan, rules, budget)
            self.assertEqual(simulated, (state['score'], OUTCOMES[state['end']]),
                             seed)
            checked += 1
        self.assertGreaterEqual(checked, 5)

    def test_no_feasible_plan_falls_back_and_still_finishes(self):
        env = DesertGoldEnv()
        state = env.reset(44, open=True, rules='balanced')
        agent = JointAgent(samples=4, max_mines=6, seed=17, pre_samples=2, top=4)
        agent.reset()
        action = agent.select_action(state)
        self.assertIsNone(agent.plan)
        self.assertTrue(agent.failed)
        self.assertEqual(action['action'], 'buy')
        for _ in range(300):
            if state['end']:
                break
            state, _, done, _ = env.step(agent.select_action(state))
            if done:
                break
        self.assertTrue(state['end'])

    def test_village_targets_include_the_return_path(self):
        terrain = ['sand'] * 49
        terrain[2] = 'village'
        path = (0, 1, 2, 48)
        actions = remaining_actions(terrain, path, 2, 1, False,
                                    PlanningRules.balanced())
        moves = [action for action in actions if action[0] == 'move']
        self.assertIn(('move', 2, 1, 1), moves)
        self.assertEqual([action[1] for action in moves], [48, 2, 1, 0])


if __name__ == '__main__':
    unittest.main()
