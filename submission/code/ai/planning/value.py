"""Monte Carlo estimates for returning after zero or more additional mines.

Returns follow the fixed path with a compass, or re-route after storm drift.
Village purchases are not modeled.
"""
from dataclasses import dataclass
import random

from ai.common import route
from ai.env import NEAR, region
from ai.planning.dominance import unavoidable_death
from ai.planning.navigation import next_step
from ai.planning.weather import Weather
from ai.planning.rules import PlanningRules

_UNSET = object()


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


def _weather_paths(state, probabilities, rng, deadline=35):
    """Sample one possible joint weather trajectory from public information."""
    current = [_sample(row, rng) for row in probabilities]
    paths = {state['day']: current}
    for day in range(state['day'] + 1, deadline + 1):
        current = [_sample(state['matrix'][w], rng) for w in current]
        paths[day] = current
    return paths


def _simulate(state, weather, mine_count, *, allow_refill=None, path=None,
              load_limit=_UNSET, rules=None, drifts=None):
    """Follow the fixed path under one sampled weather trajectory."""
    rules = rules if rules is not None else PlanningRules()
    if allow_refill is None:
        allow_refill = rules.allow_refill
    if load_limit is _UNSET:
        load_limit = rules.load_limit
    day, pos = state['day'], state['pos']
    food, water, gold = state['food'], state['water'], state['gold']
    gear = rules.tent_weight * state['tent'] + rules.compass_weight * state['compass']
    arrival = state['arrival']

    def consume(weather_type, factor):
        nonlocal food, water
        food -= factor * rules.food_consumption[weather_type]
        water -= factor * (rules.water_with_tent if state['tent'] else rules.water_consumption)[weather_type]
        return food > 0 and water > 0

    for _ in range(mine_count):
        # The real game checks capacity before consuming that day's supplies.
        if (load_limit is not None and gear + gold + rules.food_weight * food +
                rules.water_weight * water + rules.gold_per_mine > load_limit):
            break  # A planned mine became illegal, so return immediately.
        gold += rules.gold_per_mine
        if not consume(weather[day][region(pos)], rules.mining_multiplier):
            return rules.death_score, 'death'
        if day + 1 > rules.deadline:
            return rules.timeout_score, 'timeout'
        day += 1
        arrival = False

    if state['compass']:
        path = route(state['map']) if path is None else path
        index = path.index(pos)
    elif drifts is None:
        raise ValueError('drift samples are required when compass is absent')
    while pos != 0:
        if arrival and allow_refill and water < rules.refill_target:
            mass = gear + gold + rules.food_weight * food + rules.water_weight * water
            room = (rules.refill_target - water if load_limit is None else
                    max(0, (load_limit - mass) // rules.water_weight))
            water += min(rules.refill_target - water, room)
        arrival = False
        if state['compass']:
            index -= 1
            target = path[index]
        else:
            target = next_step(tuple(state['map']), pos, 0, rules.pass_days)
            if weather[day][region(target)] == 2:
                options = (target,) + NEAR[target]
                target = options[int(drifts[day] * len(options))]
        pos = target
        arrival = state['map'][pos] == 'oasis'
        if not consume(weather[day][region(pos)], 1):
            return rules.death_score, 'death'
        span = rules.pass_days if state['map'][pos] == 'pass' else 1
        if day + span > rules.deadline:
            return rules.timeout_score, 'timeout'
        day += span
    return state['money'] + gold * rules.gold_price(day), 'settled'


def _validate_inputs(state, max_mines, samples, rules, path, weather_model):
    if not isinstance(rules, PlanningRules):
        raise ValueError('rules must be a PlanningRules instance')
    if type(max_mines) is not int or max_mines < 0:
        raise ValueError('max_mines must be a nonnegative integer')
    if type(samples) is not int or samples < 1:
        raise ValueError('samples must be a positive integer')
    if state['end'] or state['pos'] != 48 or not 1 <= state['day'] <= rules.deadline:
        raise ValueError('expected an active state at the mine')
    if not state['compass'] and path is not None:
        raise ValueError('custom fixed paths require a compass; storm drift uses adaptive routing')
    if max_mines and 'mine' not in state['legal']['actions']:
        raise ValueError('mining is not legal in this state')
    if 'matrix' not in state:
        raise ValueError('planning requires the public weather transition matrix')
    if path is not None:
        if (len(path) < 2 or any(type(pos) is not int or not 0 <= pos < 49 for pos in path) or
                len(set(path)) != len(path) or
                path[0] != 0 or path[-1] != 48 or
                any(b not in NEAR[a] for a, b in zip(path, path[1:]))):
            raise ValueError('path must be an adjacent traversable path from base to mine')
    probabilities = (weather_model if weather_model is not None else Weather()).predict(state, horizon=0)
    from ai.contracts import validate_forecast
    validate_forecast(probabilities)
    return probabilities


def _summarize(values, outcomes):
    n = len(values)
    mean = sum(values) / n
    standard_error = (sum((x - mean) ** 2 for x in values) /
                      (n * (n - 1))) ** 0.5 if n > 1 else float('nan')
    return ValueEstimate(mean, outcomes.count('death') / n,
                         outcomes.count('timeout') / n,
                         outcomes.count('settled') / n, n, standard_error)


def _certain_death(rules, samples):
    error = 0.0 if samples > 1 else float('nan')
    return ValueEstimate(rules.death_score, 1.0, 0.0, 0.0, samples, error)


def estimate_plans(state, *, max_mines=3, samples=1000, seed=17,
                   allow_refill=None, path=None, load_limit=_UNSET, rules=None,
                   weather_model=None):
    """Compare 0..max_mines additional mines followed by a fixed return.

    Each plan uses identical sampled weather paths. Plans return early when
    another mine becomes illegal. No real future weather or game seed is used.
    """
    rules = rules if rules is not None else PlanningRules()
    probabilities = _validate_inputs(state, max_mines, samples, rules, path, weather_model)
    if unavoidable_death(state, rules, max_mines, path):
        return {count: _certain_death(rules, samples) for count in range(max_mines + 1)}
    rng = random.Random(seed)
    scores = [[] for _ in range(max_mines + 1)]
    outcomes = [[] for _ in scores]
    for _ in range(samples):
        weather = _weather_paths(state, probabilities, rng, rules.deadline)
        drifts = ({day: rng.random() for day in range(state['day'], rules.deadline + 1)}
                  if not state['compass'] else None)
        for count in range(max_mines + 1):
            score, outcome = _simulate(state, weather, count,
                                       allow_refill=allow_refill, path=path,
                                       load_limit=load_limit, rules=rules, drifts=drifts)
            scores[count].append(score)
            outcomes[count].append(outcome)
    return {count: _summarize(values, outcomes[count]) for count, values in enumerate(scores)}


def estimate_adaptive(state, *, max_mines=3, samples=256, seed=17,
                      rules=None, path=None, weather_model=None):
    """Compare return with one mine then a weather-conditioned continuation.

    Each half of the sampled worlds chooses a continuation for each observable
    next-day mine weather; the other half evaluates it. Cross-fitting prevents
    a simulated policy from seeing the future of the worlds used to score it.
    """
    if type(samples) is not int or samples < 2:
        raise ValueError('adaptive planning needs at least two samples')
    if type(max_mines) is not int or max_mines < 1:
        raise ValueError('adaptive planning needs at least one possible mine')
    rules = rules if rules is not None else PlanningRules()
    probabilities = _validate_inputs(state, max_mines, samples, rules, path, weather_model)
    if unavoidable_death(state, rules, max_mines, path):
        estimate = _certain_death(rules, samples)
        return {action: estimate for action in (0, 1)}
    rng = random.Random(seed)
    worlds = [[], []]
    for index in range(samples):
        weather = _weather_paths(state, probabilities, rng, rules.deadline)
        drifts = ({day: rng.random() for day in range(state['day'], rules.deadline + 1)}
                  if not state['compass'] else None)
        values = [_simulate(state, weather, count, path=path, rules=rules, drifts=drifts)
                  for count in range(max_mines + 1)]
        tomorrow = (weather[state['day'] + 1][region(state['pos'])]
                    if state['day'] < rules.deadline else -1)
        worlds[index % 2].append((tomorrow, values))

    def fit_policy(training):
        groups = {}
        for observed, values in training:
            groups.setdefault(observed, []).append(values)
        return {observed: max(range(1, max_mines + 1),
                              key=lambda count: sum(row[count][0] for row in values) / len(values))
                for observed, values in groups.items()}

    scores = [[], []]
    outcomes = [[], []]
    for fold in (0, 1):
        policy = fit_policy(worlds[1 - fold])
        for observed, values in worlds[fold]:
            for action, count in ((0, 0), (1, policy.get(observed, 1))):
                score, outcome = values[count]
                scores[action].append(score)
                outcomes[action].append(outcome)
    return {action: _summarize(scores[action], outcomes[action]) for action in (0, 1)}


def estimate_action(state, action, *, samples=1000, seed=17):
    """Compatibility wrapper for immediate return or one mine then return."""
    if action not in ('return', 'mine'):
        raise ValueError("action must be 'return' or 'mine'")
    count = int(action == 'mine')
    return estimate_plans(state, max_mines=count, samples=samples, seed=seed)[count]
