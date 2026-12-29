"""Free-purchase and route planning for the balanced-rule extension.

This module is deliberately separate from the fixed-condition mine-decision
experiment in :mod:`ai.planning.value`.  It plans day-0 purchases, equipment,
a route through villages/oases, and a fixed number of mines.  Village food and
water purchases and oasis refills are part of the simulated policy.

The planner reads only public information from the day-0 observation: the map,
the public weather transition matrix, the initial weather, the rules, and the
starting cash.  It never reads hidden weather, storm drift, or the game seed.

The target formulas used by the village purchase heuristic approximate the
demand of every remaining segment with a 25% chance of storm (food) or hot
weather (water without a tent).  This is a planning margin, not a forecast of
the current game's hidden weather.  Plans are scored by Monte Carlo rollouts
sampled from the public transition matrix.
"""
from dataclasses import dataclass
import math
import random
import time

from ai.env import CAP, region
from ai.planning.navigation import shortest_path
from ai.planning.rules import PlanningRules


@dataclass(frozen=True)
class JointPlan:
    """A day-0 purchase/route decision executed for one episode."""
    path: tuple
    mines: int
    tent: int
    food: int
    water: int
    compass: int = 1
    zf: float = 2.0
    zw: float = 2.0


def path_days(terrain, path, pass_days=2):
    """Calendar days needed to follow ``path`` in one direction."""
    return sum(pass_days if terrain[pos] == 'pass' else 1 for pos in path[1:])


def candidate_paths(terrain, rules, max_days=None):
    """Return simple camp-to-mine paths that touch at most two supply points.

    The candidate set contains the shortest direct path, paths through one
    village/oasis, and paths through two distinct villages/oases in either
    order.  Only paths whose one-way duration fits ``max_days`` are returned.
    """
    terrain = tuple(terrain)
    if max_days is None:
        max_days = max(0, (rules.deadline - 1) // 2)
    points = [pos for pos, kind in enumerate(terrain) if kind in ('oasis', 'village')]
    found = {}

    def add(path):
        if len(set(path)) != len(path):
            return
        days = path_days(terrain, path, rules.pass_days)
        if days <= max_days:
            found[path] = days

    add(shortest_path(terrain, 0, 48, rules.pass_days))
    for point in points:
        first = shortest_path(terrain, 0, point, rules.pass_days)
        last = shortest_path(terrain, point, 48, rules.pass_days)
        add(first + last[1:])
    for first_point in points:
        for second_point in points:
            if first_point == second_point:
                continue
            a = shortest_path(terrain, 0, first_point, rules.pass_days)
            b = shortest_path(terrain, first_point, second_point, rules.pass_days)
            c = shortest_path(terrain, second_point, 48, rules.pass_days)
            add(a + b[1:] + c[1:])
    return sorted(((path, days) for path, days in found.items()), key=lambda item: item[1])


def make_stream(terrain, path, mines, rules):
    """Build the full action stream as (kind, landing_cell, factor, days)."""
    stream = []
    for pos in path[1:]:
        stream.append(('move', pos, 1, rules.pass_days if terrain[pos] == 'pass' else 1))
    for _ in range(mines):
        stream.append(('mine', 48, rules.mining_multiplier, 1))
    for pos in path[-2::-1]:
        stream.append(('move', pos, 1, rules.pass_days if terrain[pos] == 'pass' else 1))
    return stream


def expected_targets(actions, tent, rules, zf=2.0, zw=2.0):
    """Return (food_target, water_target) for a list of stream actions.

    The formula uses the planning margin described in the module docstring.
    ``actions`` are stream tuples; their third item is the consumption factor.
    """
    units = sum(action[2] for action in actions)
    squares = sum(action[2] ** 2 for action in actions)
    if tent:
        water = units + 1
    else:
        water = math.ceil(1.5 * units + zw * math.sqrt(0.75 * squares)) + 1
    food = math.ceil(1.25 * units + zf * math.sqrt(0.1875 * squares)) + 1
    return food, water


def remaining_actions(terrain, path, index, mines_left, returning, rules):
    """Actions remaining from ``path[index]`` under the planned route."""
    stream = []
    if not returning:
        for pos in path[index + 1:]:
            stream.append(('move', pos, 1,
                           rules.pass_days if terrain[pos] == 'pass' else 1))
        for _ in range(max(0, mines_left)):
            stream.append(('mine', 48, rules.mining_multiplier, 1))
        for pos in path[-2::-1]:
            stream.append(('move', pos, 1,
                           rules.pass_days if terrain[pos] == 'pass' else 1))
    else:
        for pos in path[index - 1::-1]:
            stream.append(('move', pos, 1,
                           rules.pass_days if terrain[pos] == 'pass' else 1))
    return stream


def water_segments(terrain, stream):
    """Split a stream into segments between base/oases/villages."""
    segments, current = [], []
    for action in stream:
        current.append(action)
        if action[0] == 'move' and (action[1] == 0 or terrain[action[1]] in ('oasis', 'village')):
            segments.append(current)
            current = []
    if current:
        raise ValueError('action stream does not end at a water source')
    return segments


def food_segments(terrain, stream):
    """Split a stream into segments between base/villages (food sources)."""
    segments, current = [], []
    for action in stream:
        current.append(action)
        if action[0] == 'move' and (action[1] == 0 or terrain[action[1]] == 'village'):
            segments.append(current)
            current = []
    if current:
        raise ValueError('action stream does not end at a food source')
    return segments


def _mass(state, rules):
    return (state['gold'] + rules.food_weight * state['food'] +
            rules.water_weight * state['water'] +
            rules.tent_weight * state['tent'] + rules.compass_weight * state['compass'])


def village_purchase(terrain, path, index, mines_left, returning, state, rules,
                     zf=2.0, zw=2.0):
    """Choose how much water and food to buy when standing in a village.

    The village charges twice the base price.  Purchases happen without using
    action time.  Capacity, current stock, cash, and the next supply source
    bound the result.
    """
    actions = remaining_actions(terrain, path, index, mines_left, returning, rules)
    next_water = next_food = None
    for offset, action in enumerate(actions):
        if action[0] != 'move':
            continue
        cell = action[1]
        if next_water is None and (cell == 0 or terrain[cell] in ('oasis', 'village')):
            next_water = offset
        if next_food is None and (cell == 0 or terrain[cell] == 'village'):
            next_food = offset
    if next_water is None or next_food is None:
        return 0, 0

    _, water_target = expected_targets(actions[:next_water + 1], state['tent'], rules, zf, zw)
    food_target, _ = expected_targets(actions[:next_food + 1], state['tent'], rules, zf, zw)

    room = None
    if rules.load_limit is not None:
        room = max(0, rules.load_limit - _mass(state, rules))
    water_cap = CAP['water']
    food_cap = CAP['food']

    want_water = max(0, min(water_cap, water_target) - state['water'])
    if room is not None:
        want_water = min(want_water, room // rules.water_weight)
    buy_water = min(want_water, state['money'] // (2 * rules.water_price))
    buy_water = max(0, int(buy_water))

    money = state['money'] - buy_water * 2 * rules.water_price
    water = state['water'] + buy_water
    if room is not None:
        room -= buy_water * rules.water_weight
    want_food = max(0, min(food_cap, food_target) - state['food'])
    if room is not None:
        want_food = min(want_food, room // rules.food_weight)
    buy_food = min(want_food, money // (2 * rules.food_price))
    buy_food = max(0, int(buy_food))
    return buy_water, buy_food


def sample_weathers(matrix, initial, count, rng, deadline):
    """Sample ``count`` complete weather trajectories from public information."""
    worlds = []
    for _ in range(count):
        rows = [list(initial)]
        previous = list(initial)
        for _day in range(1, deadline + 1):
            row = []
            for weather in previous:
                a, b, _ = matrix[weather]
                roll = rng.randrange(20)
                row.append(0 if roll < a else 1 if roll < a + b else 2)
            rows.append(row)
            previous = row
        worlds.append(rows)
    return worlds


def simulate_joint(terrain, days, plan, rules, budget):
    """Run one planned episode under a concrete weather trajectory.

    ``days`` is a sequence indexed by day whose rows contain four region
    weather values.  ``budget`` is the cash available before day-0 purchases.
    Returns ``(score, end)`` or ``(None, 'invalid')`` for an infeasible plan.
    """
    terrain = tuple(terrain)
    cost = (plan.food * rules.food_price + plan.water * rules.water_price +
            plan.tent * rules.tent_price + plan.compass * rules.compass_price)
    money = budget - cost
    if money < 0 or plan.food < 0 or plan.water < 0:
        return None, 'invalid'
    if plan.food > CAP['food'] or plan.water > CAP['water'] or plan.tent > 1 or plan.compass > 1:
        return None, 'invalid'
    gear = rules.tent_weight * plan.tent + rules.compass_weight * plan.compass
    if (rules.load_limit is not None and
            gear + rules.food_weight * plan.food + rules.water_weight * plan.water > rules.load_limit):
        return None, 'invalid'
    if not plan.compass:
        raise ValueError('joint plans require a compass')

    food, water, gold = plan.food, plan.water, 0
    day, index, phase, mined = 1, 0, 0, 0

    def consume(kind, cell):
        nonlocal food, water, day, gold
        weather = days[day][region(cell)]
        factor = rules.mining_multiplier if kind == 'mine' else 1
        if kind == 'mine':
            gold += rules.gold_per_mine
        food = max(0, food - factor * rules.food_consumption[weather])
        water_rule = rules.water_with_tent if plan.tent else rules.water_consumption
        water = max(0, water - factor * water_rule[weather])
        span = rules.pass_days if (kind == 'move' and terrain[cell] == 'pass') else 1
        if not food or not water:
            return 'death'
        if day + span > rules.deadline:
            day = rules.deadline
            return 'timeout'
        day += span
        return None

    def supply(cell, mines_left):
        nonlocal food, water, money
        if rules.allow_refill and terrain[cell] == 'oasis':
            if water < CAP['water']:
                room = None
                if rules.load_limit is not None:
                    room = max(0, rules.load_limit - (
                        gold + gear + rules.food_weight * food + rules.water_weight * water))
                if room is None or room >= rules.water_weight:
                    amount = CAP['water'] - water
                    if room is not None:
                        amount = min(amount, room // rules.water_weight)
                    water += max(0, amount)
        elif terrain[cell] == 'village':
            state = dict(food=food, water=water, money=money, gold=gold,
                         tent=plan.tent, compass=plan.compass)
            buy_water, buy_food = village_purchase(
                terrain, plan.path, index, mines_left, phase == 1,
                state, rules, plan.zf, plan.zw)
            if buy_water:
                money -= buy_water * 2 * rules.water_price
                water += buy_water
            if buy_food:
                money -= buy_food * 2 * rules.food_price
                food += buy_food

    for pos in plan.path[1:]:
        index = plan.path.index(pos)
        outcome = consume('move', pos)
        if outcome:
            return (rules.death_score if outcome == 'death' else rules.timeout_score), (
                'death' if outcome == 'death' else 'timeout')
        supply(pos, plan.mines - mined)
    phase = 1
    for _ in range(plan.mines):
        room = None
        if rules.load_limit is not None:
            room = rules.load_limit - (
                gold + gear + rules.food_weight * food + rules.water_weight * water)
        if room is not None and room < rules.gold_per_mine:
            break
        outcome = consume('mine', 48)
        if outcome:
            return (rules.death_score if outcome == 'death' else rules.timeout_score), (
                'death' if outcome == 'death' else 'timeout')
        mined += 1
    for pos in plan.path[-2::-1]:
        index = plan.path.index(pos)
        outcome = consume('move', pos)
        if outcome:
            return (rules.death_score if outcome == 'death' else rules.timeout_score), (
                'death' if outcome == 'death' else 'timeout')
        if pos == 0:
            return money + gold * rules.gold_price(day), 'settled'
        supply(pos, plan.mines - mined)
    return (rules.death_score), 'death'


def _mean(values):
    return sum(values) / len(values) if values else -1e18


def evaluate_plan(plan, terrain, weathers, rules, budget):
    scores, outcomes = [], []
    for days in weathers:
        score, outcome = simulate_joint(terrain, days, plan, rules, budget)
        scores.append(-1e18 if score is None else score)
        outcomes.append(outcome)
    return _mean(scores), outcomes


def enumerate_plans(state, rules, max_mines=6, zf=2.0, zw=2.0, tents=(0, 1),
                    max_days=None):
    """Enumerate feasible day-0 plans for the public map and budget."""
    terrain = tuple(state['map'])
    paths = candidate_paths(terrain, rules, max_days)
    plans = []
    for tent in tents:
        if tent not in (0, 1):
            raise ValueError('tent must be 0 or 1')
        gear = rules.tent_weight * tent + rules.compass_weight
        gear_price = rules.tent_price * tent + rules.compass_price
        for path, one_way in paths:
            max_for_path = min(max_mines, rules.deadline - 1 - 2 * one_way)
            if max_for_path < 0:
                continue
            for mines in range(max_for_path + 1):
                stream = make_stream(terrain, path, mines, rules)
                water_units = water_segments(terrain, stream)
                feasible = True
                for segment in water_units:
                    _, target = expected_targets(segment, tent, rules, zf, zw)
                    if target > CAP['water']:
                        feasible = False
                        break
                if not feasible:
                    continue
                _, start_water = expected_targets(water_units[0], tent, rules, zf, zw)
                if start_water > CAP['water']:
                    continue
                first_food = food_segments(terrain, stream)[0]
                minimum_food = expected_targets(first_food, tent, rules, 0.0, zw)[0]
                food_limit = (CAP['food'] if rules.load_limit is None else
                              (rules.load_limit - gear - rules.water_weight * start_water) //
                              rules.food_weight)
                cash_limit = (state['money'] - gear_price -
                              rules.water_price * start_water) // rules.food_price
                food_max = min(CAP['food'], food_limit, cash_limit)
                if food_max < minimum_food:
                    continue
                options = list(range(minimum_food, food_max + 1, 2))
                if food_max not in options:
                    options.append(food_max)
                for food in options:
                    plans.append(JointPlan(path=path, mines=mines, tent=tent,
                                           food=food, water=start_water,
                                           compass=1, zf=zf, zw=zw))
    return plans


def choose_joint_plan(state, *, rules, max_mines=6, pre_samples=8, samples=64,
                      top=32, seed=17, zf=2.0, zw=2.0, tents=(0, 1),
                      stats=None):
    """Choose the highest-expected-score plan from public day-0 information."""
    if not isinstance(rules, PlanningRules):
        raise ValueError('rules must be a PlanningRules instance')
    if type(max_mines) is not int or max_mines < 0:
        raise ValueError('max_mines must be a nonnegative integer')
    for name, value in (('pre_samples', pre_samples), ('samples', samples), ('top', top)):
        if type(value) is not int or value < 1:
            raise ValueError(f'{name} must be a positive integer')
    if state.get('end') or state.get('day') != 0 or state.get('pos') != 0:
        raise ValueError('joint planning expects an active day-0 state at base')
    if 'matrix' not in state or 'initial' not in state:
        raise ValueError('joint planning requires the public matrix and initial weather')
    matrix, initial = state['matrix'], state['initial']
    if (len(matrix) != 3 or any(len(row) != 3 or
                                any(type(x) is not int or x < 0 for x in row) or sum(row) != 20
                                for row in matrix)):
        raise ValueError('expected a 3x3 integer transition matrix with row sums of 20')
    if len(initial) != 4 or any(type(w) is not int or w not in range(3) for w in initial):
        raise ValueError('expected four initial weather values')

    started = time.perf_counter()
    terrain = tuple(state['map'])
    plans = enumerate_plans(state, rules, max_mines=max_mines, zf=zf, zw=zw, tents=tents)
    result = None
    if plans:
        rng = random.Random(seed)
        first_worlds = sample_weathers(matrix, initial, pre_samples, rng, rules.deadline)
        scored = []
        for plan in plans:
            mean_score, outcomes = evaluate_plan(plan, terrain, first_worlds, rules,
                                                 state['money'])
            scored.append((mean_score, plan, outcomes))
        scored.sort(key=lambda item: -item[0])
        candidates = [plan for _, plan, _ in scored[:top]]
        worlds = sample_weathers(matrix, initial, samples, rng, rules.deadline)
        best_score, best_outcomes = -1e18, []
        for plan in candidates:
            mean_score, outcomes = evaluate_plan(plan, terrain, worlds, rules,
                                                 state['money'])
            if mean_score > best_score:
                best_score, result, best_outcomes = mean_score, plan, outcomes
    else:
        best_score, best_outcomes = -1e18, []
    if stats is not None:
        stats.update(plans=len(plans),
                     time_ms=(time.perf_counter() - started) * 1000.0,
                     best_mean=best_score,
                     best_end_counts={name: best_outcomes.count(name)
                                      for name in ('settled', 'death', 'timeout', 'invalid')})
    return result
