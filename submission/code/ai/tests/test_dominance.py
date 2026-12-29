import unittest

from ai import DesertGoldEnv
from ai.common import route
from ai.planning.dominance import unavoidable_death
from ai.planning.rules import PlanningRules
from ai.planning.value import estimate_plans


class DominanceTests(unittest.TestCase):
    def make_state(self, seed=0, *, day=15, food=30, water=12, compass=1, tent=0):
        env = DesertGoldEnv()
        env.reset(seed, open=True)
        env._g.update(day=day, pos=48, food=food, water=water, gold=0,
                      compass=compass, tent=tent, arrival=False, history=[], extras=[])
        return env.get_observation()

    def test_requires_compass_and_mine(self):
        state = self.make_state(food=0, compass=0)
        self.assertFalse(unavoidable_death(state, PlanningRules(), 0))
        state = self.make_state(food=0)
        state['pos'] = 47
        self.assertFalse(unavoidable_death(state, PlanningRules(), 0))

    def test_food_bound_is_conservative(self):
        state = self.make_state(food=12, water=25)
        moves = len(route(state['map'])) - 1
        self.assertTrue(unavoidable_death(state, PlanningRules(), 0))
        state['food'] = moves + 1
        self.assertFalse(unavoidable_death(state, PlanningRules(), 0))
        # Mining only consumes more food, so a shortage for the bare return
        # also proves death for every mining count.
        state['food'] = moves
        for max_mines in range(4):
            self.assertTrue(unavoidable_death(state, PlanningRules(), max_mines))

    def test_oasis_resets_the_water_segment(self):
        state = self.make_state(water=12, food=60)
        path = route(state['map'])
        self.assertTrue(any(state['map'][pos] == 'oasis' for pos in path[1:-1]))
        # Twelve units of water exactly cover the number of return moves, so
        # without the oasis this would be death. The oasis falls on the way
        # home and refills, so the claim must not be made.
        self.assertEqual(len(path) - 1, 12)
        self.assertFalse(unavoidable_death(state, PlanningRules(), 0))
        # Reaching the first oasis itself requires more than its distance.
        moves = tuple(reversed(path[:-1]))
        first_oasis = next(i for i, pos in enumerate(moves, 1) if state['map'][pos] == 'oasis')
        state['water'] = first_oasis
        self.assertTrue(unavoidable_death(state, PlanningRules(), 0))

    def test_no_oasis_path_can_prove_death(self):
        state = self.make_state(water=13, food=60)
        path = (0, 1, 2, 3, 10, 17, 24, 31, 38, 39, 46, 47, 48)
        self.assertFalse(any(state['map'][pos] == 'oasis' for pos in path[1:-1]))
        state['water'] = len(path) - 1
        self.assertTrue(unavoidable_death(state, PlanningRules(), 0, path=path))
        state['water'] += 1
        self.assertFalse(unavoidable_death(state, PlanningRules(), 0, path=path))

    def test_timeout_bound_disables_the_claim(self):
        state = self.make_state(day=35, food=0)
        self.assertFalse(unavoidable_death(state, PlanningRules(), 1))

    def test_estimate_plans_shortcuts_all_counts(self):
        state = self.make_state(food=1)
        estimates = estimate_plans(state, max_mines=3, samples=16)
        self.assertEqual(set(estimates), {0, 1, 2, 3})
        for estimate in estimates.values():
            self.assertEqual(estimate.mean_score, -10000)
            self.assertEqual(estimate.death_rate, 1.0)
            self.assertEqual(estimate.settlement_rate, 0.0)
            self.assertEqual(estimate.timeout_rate, 0.0)
            self.assertEqual(estimate.samples, 16)


if __name__ == '__main__':
    unittest.main()
