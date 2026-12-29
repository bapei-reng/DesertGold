"""Monte Carlo estimates for returning after zero or more additional mines.

The controlled experiment uses a compass, a fixed return route and no shopping.
"""
from dataclasses import dataclass
import random

from ai.common import route
from ai.env import region
from ai.planning.weather import Weather


@dataclass(frozen=True)
class ValueEstimate:
    mean_score: float
    death_rate: float
    timeout_rate: float
    settlement_rate: float
    samples: int
    standard_error: float


def _sample(weights, rng):
    cutoff = rng.random() * sum(weights)
    for i, weight in enumerate(weights):
        cutoff -= weight
        if cutoff < 0:
            return i
    return len(weights) - 1


def _weather_paths(state, probabilities, rng):
    """Sample one possible joint weather trajectory from public information."""
    current = [_sample(row, rng) for row in probabilities]
    paths = {state['day']: current}
    for day in range(state['day'] + 1, 36):
        current = [_sample(state['matrix'][w], rng) for w in current]
        paths[day] = current
    return paths


def _simulate(state, weather, mine_count, *, allow_refill=True, path=None, load_limit=1000):
    """Follow the fixed path under one sampled weather trajectory."""
    day, pos = state['day'], state['pos']
    food, water, gold = state['food'], state['water'], state['gold']
    gear = 400 * state['tent'] + 100 * state['compass']
    arrival = state['arrival']

    def consume(weather_type, factor):
        nonlocal food, water
        food -= factor * (2 if weather_type == 2 else 1)
        water -= factor * (3 if weather_type == 1 and not state['tent'] else 1)
        return food > 0 and water > 0

    for _ in range(mine_count):
        # The real game checks capacity before consuming that day's supplies.
        if load_limit is not None and gear + gold + 10 * food + 25 * water + 50 > load_limit:
            break  # A planned mine became illegal, so return immediately.
        gold += 50
        if not consume(weather[day][region(pos)], 2):
            return -10000, 'death'
        if day + 1 > 35:
            return 0, 'timeout'
        day += 1
        arrival = False

    path = route(state['map']) if path is None else path
    index = path.index(pos)
    for target in reversed(path[:index]):
        if arrival and allow_refill:
            mass = gear + gold + 10 * food + 25 * water
            room = 25 - water if load_limit is None else max(0, (load_limit - mass) // 25)
            water += min(25 - water, room)
        arrival = False
        pos = target
        arrival = state['map'][pos] == 'oasis'
        if not consume(weather[day][region(pos)], 1):
            return -10000, 'death'
        span = 2 if state['map'][pos] == 'pass' else 1
        if day + span > 35:
            return 0, 'timeout'
        day += span
    return state['money'] + gold * (100 - max(0, day - 29) * 10), 'settled'


def estimate_plans(state, *, max_mines=3, samples=1000, seed=17,
                   allow_refill=True, path=None, load_limit=1000):
    """Compare 0..max_mines additional mines followed by a fixed return.

    Each plan uses identical sampled weather paths. Plans return early when
    another mine becomes illegal. No real future weather or game seed is used.
    """
    if type(max_mines) is not int or max_mines < 0:
        raise ValueError('max_mines must be a nonnegative integer')
    if type(samples) is not int or samples < 1:
        raise ValueError('samples must be a positive integer')
    if state['end'] or state['pos'] != 48 or not 1 <= state['day'] <= 35:
        raise ValueError('expected an active state at the mine')
    if not state['compass']:
        raise ValueError('the fixed-route estimator requires a compass')
    if max_mines and 'mine' not in state['legal']['actions']:
        raise ValueError('mining is not legal in this state')
    probabilities = Weather().predict(state, horizon=0)
    rng = random.Random(seed)
    scores = [[] for _ in range(max_mines + 1)]
    outcomes = [dict(death=0, timeout=0, settled=0) for _ in scores]
    for _ in range(samples):
        weather = _weather_paths(state, probabilities, rng)
        for count in range(max_mines + 1):
            score, outcome = _simulate(state, weather, count,
                                       allow_refill=allow_refill, path=path,
                                       load_limit=load_limit)
            scores[count].append(score)
            outcomes[count][outcome] += 1
    estimates = {}
    for count, values in enumerate(scores):
        mean = sum(values) / samples
        standard_error = (sum((x - mean) ** 2 for x in values) /
                          (samples * (samples - 1))) ** 0.5 if samples > 1 else float('nan')
        rates = outcomes[count]
        estimates[count] = ValueEstimate(mean, rates['death'] / samples,
                                          rates['timeout'] / samples,
                                          rates['settled'] / samples,
                                          samples, standard_error)
    return estimates


def estimate_action(state, action, *, samples=1000, seed=17):
    """Compatibility wrapper for immediate return or one mine then return."""
    if action not in ('return', 'mine'):
        raise ValueError("action must be 'return' or 'mine'")
    count = int(action == 'mine')
    return estimate_plans(state, max_mines=count, samples=samples, seed=seed)[count]
