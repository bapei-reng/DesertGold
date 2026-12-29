"""20-day weather-only experiment. Run with python -m ai.planning.weather_experiment.

The test harness replenishes supplies to keep the player stationary for 20 days.
This deliberately bypasses the resource rules and is not a game-score test.
The forecast receives only public observations, never the generated future.
"""
from math import log
from ai import DesertGoldEnv
from ai.planning.weather import Weather

summary = {name: {'correct': 0, 'brier': 0.0, 'log': 0.0} for name in ('model', 'persist', 'uniform')}
print('seed  matrix                         initial  correct/20  brier')
for seed in range(10):
    env, model = DesertGoldEnv(), Weather()
    state = env.reset(seed, open=True)
    matrix, initial = state['matrix'], state['initial']
    for item, count in [('food', 1), ('water', 1)]:
        state, *_ = env.step({'action': 'buy', 'item': item, 'count': count})
    state, *_ = env.step({'action': 'begin'})
    hits, bs = 0, 0.0
    for _ in range(20):
        # Isolate weather forecasting from the limited game supplies.
        env._g.update(food=100, water=100)
        state = env.get_observation()
        region = state['region']
        predictions = {'model': model.predict(state, 1)[region],
                       'persist': [float(i == state['weather']) for i in range(3)],
                       'uniform': [1/3]*3}
        state, _, done, _ = env.step({'action':'stay'})
        if done:
            raise RuntimeError('unexpected end')
        actual = state['weather']
        for name, p in predictions.items():
            # Break ties uniformly as expected accuracy, avoiding arbitrary tie bias.
            maxp = max(p)
            winners = [i for i, q in enumerate(p) if abs(q-maxp) < 1e-12]
            hit = (1 / len(winners)) if actual in winners else 0
            brier = sum((q - (i == actual))**2 for i, q in enumerate(p))
            summary[name]['correct'] += hit
            summary[name]['brier'] += brier
            summary[name]['log'] += -log(max(p[actual], 1e-15))
            if name == 'model':
                hits += hit
                bs += brier
    print(f'{seed:4}  {str(matrix):30} {str(initial):12} {hits:5.2f}/20  {bs/20:.3f}')
for name, v in summary.items():
    print(name, 'accuracy', round(v['correct']/200, 4), 'brier', round(v['brier']/200, 4), 'logloss', round(v['log']/200, 4))
