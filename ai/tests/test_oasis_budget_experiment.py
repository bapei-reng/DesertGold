import unittest

from ai.planning.experiments.oasis_budget.experiment import OasisEnv, next_step, play, simulate_return


class OasisExperimentTests(unittest.TestCase):
    def test_refill_at_oasis_ignores_load_but_obeys_water_target(self):
        env = OasisEnv()
        env.reset(20261124, open=True)
        env._g.update(day=2, pos=3, food=80, water=5, tent=1, compass=1, arrival=True)
        state = env.get_observation()
        self.assertGreater(state['load'], 1000)
        self.assertIn('refill', state['legal']['actions'])
        state, reward, done, info = env.step({'action': 'refill'})
        self.assertEqual((state['water'], state['day'], reward, done, info['span']), (25, 2, 0, False, 0))
        self.assertNotIn('refill', state['legal']['actions'])
        env._g.update(arrival=True, water=30)
        self.assertNotIn('refill', env.get_observation()['legal']['actions'])

    def test_return_simulation_matches_environment(self):
        for seed in range(40):
            for compass in (0, 1):
                for mines in range(4):
                    env = OasisEnv()
                    env.reset(seed, open=True)
                    env._g.update(day=15, pos=48, food=30, water=10, gold=0,
                                  tent=0, compass=compass, history=[], extras=[])
                    state = env.get_observation()
                    weather = dict(enumerate(env._days))
                    drifts = dict(enumerate(env._drifts))
                    expected = simulate_return(state, weather, drifts, mines)
                    for _ in range(mines):
                        state, *_ = env.step({'action': 'mine'})
                        if state['end']:
                            break
                    while not state['end']:
                        if 'refill' in state['legal']['actions']:
                            action = {'action': 'refill'}
                        elif state['pos'] == 0:
                            action = {'action': 'settle'}
                        else:
                            action = {'action': 'move', 'target': next_step(tuple(state['map']), state['pos'], 0)}
                        state, *_ = env.step(action)
                    self.assertEqual(expected, state['score'], (seed, compass, mines))

    def test_equipment_options_run(self):
        for equipment in ('none', 'tent', 'compass', 'both'):
            result = play(1500, equipment, 20261124, 5)
            self.assertIn(result['end'], ('已结算', '给养耗尽', '超时未结算'))


if __name__ == '__main__':
    unittest.main()
