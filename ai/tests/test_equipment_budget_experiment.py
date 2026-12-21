import unittest

from ai.planning.experiments.equipment_budget.experiment import next_step, play, simulate_return
from ai.planning.experiments.initial_budget.experiment_snapshot import UnlimitedLoadEnv


class EquipmentExperimentTests(unittest.TestCase):
    def test_simulated_return_matches_game_with_and_without_compass(self):
        for seed in range(40):
            for compass in (0, 1):
                for mines in range(4):
                    env = UnlimitedLoadEnv()
                    env.reset(seed, open=True)
                    env._g.update(day=15, pos=48, food=30, water=25, gold=0,
                                  tent=0, compass=compass, history=[], extras=[])
                    state = env.get_observation()
                    # Actual weather and drift are accessed only for parity tests.
                    weather = dict(enumerate(env._days))
                    drifts = dict(enumerate(env._drifts))
                    expected = simulate_return(state, weather, drifts, mines)
                    for _ in range(mines):
                        state, _, done, _ = env.step({'action': 'mine'})
                        if done:
                            break
                    while not state['end']:
                        if state['pos'] == 0:
                            state, *_ = env.step({'action': 'settle'})
                        else:
                            target = next_step(tuple(state['map']), state['pos'], 0)
                            state, *_ = env.step({'action': 'move', 'target': target})
                    self.assertEqual(expected, state['score'], (seed, compass, mines))

    def test_four_equipment_choices_run(self):
        for equipment in ('none', 'tent', 'compass', 'both'):
            result = play(1500, equipment, 20261124, 5)
            self.assertIn(result['end'], ('已结算', '给养耗尽', '超时未结算'))


if __name__ == '__main__':
    unittest.main()
