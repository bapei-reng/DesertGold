import unittest

from ai import DesertGoldEnv
from ai.contracts import validate_forecast
from ai.planning.weather import Weather


class WeatherTests(unittest.TestCase):
    def setUp(self):
        self.model = Weather()
        self.state = {
            'day': 0, 'region': 0, 'weather': 0, 'history': [],
            'initial': [0, 1, 2, 0],
            'matrix': [[10, 6, 4], [4, 12, 4], [2, 4, 14]],
        }

    def assert_row(self, actual, expected):
        for a, b in zip(actual, expected):
            self.assertAlmostEqual(a, b)

    def test_initial_and_hand_calculated_transitions(self):
        self.assertEqual(self.model.predict(self.state, 0),
                         [[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 0, 0]])
        one = self.model.predict(self.state, 1)
        validate_forecast(one)
        self.assert_row(one[0], [.5, .3, .2])
        self.assert_row(self.model.predict(self.state, 2)[0], [.33, .37, .30])

    def test_history_landing_weather_and_day_gap(self):
        self.state.update(day=4, region=3, weather=1, history=[
            {'day': 1, 'pos': 4, 'weather': 2},
            {'day': 2, 'pos': 21, 'weather': 0},
        ])
        result = self.model.predict(self.state, 0)
        # NE was seen in storm on day 1, then evolved for three days.
        self.assert_row(result[1], [.193, .332, .475])
        # SW was seen clear on day 2, then evolved twice.
        self.assert_row(result[2], [.33, .37, .30])
        self.assertEqual(result[3], [0, 1, 0])
        self.assertEqual(result, self.model.predict(self.state, 0))
        self.model.reset()
        self.assertEqual(result, self.model.predict(self.state, 0))

    def test_current_observation_supersedes_action_day(self):
        self.state.update(day=3, region=0, weather=2,
                          history=[{'day': 1, 'pos': 0, 'weather': 0}])
        self.assertEqual(self.model.predict(self.state, 0)[0], [0, 0, 1])
        self.assert_row(self.model.predict(self.state, 1)[0], [.1, .2, .7])

    def test_real_state_and_public_mode_requirement(self):
        env = DesertGoldEnv()
        state = env.reset(20261124, open=True)
        for item in ('food', 'water'):
            state, *_ = env.step({'action': 'buy', 'item': item, 'count': 5})
        state, *_ = env.step({'action': 'begin'})
        state, *_ = env.step({'action': 'move', 'target': 1})
        rows = self.model.predict(state, 2)
        validate_forecast(rows)
        with self.assertRaises(ValueError):
            self.model.predict(env.reset(1, open=False))
        for horizon in (-1, 1.5, True):
            with self.assertRaises(ValueError):
                self.model.predict(state, horizon)


if __name__ == '__main__':
    unittest.main()
