"""Compare four equipment choices under the same purchase and planning rules.

Experimental rules remove weight and supply-quantity limits for purchasing,
enable oasis refills to 25 portions, exclude village shopping and preserve
weather, time, prices and the real no-compass drift rule.
"""
import argparse
import csv
import random
from functools import lru_cache
from heapq import heappop, heappush
from pathlib import Path

from ai.env import NEAR, region
from ai.contracts import step_result
from ai.planning.weather import Weather
from ai.planning.value import _weather_paths
from ai.planning.experiments.initial_budget.experiment_snapshot import UnlimitedLoadEnv

EQUIPMENT = {'none': (), 'tent': ('tent',), 'compass': ('compass',),
             'both': ('tent', 'compass')}
COST = {'tent': 400, 'compass': 100}


class OasisEnv(UnlimitedLoadEnv):
    """Unlimited load, with original oasis refill-to-25 semantics restored."""
    def get_legal_actions(self):
        legal = super().get_legal_actions()
        if not self._g['end'] and self._g['day'] and self._g['arrival'] and self._g['water'] < 25:
            legal['actions'].append('refill')
        return legal

    def step(self, action):
        if action.get('action') != 'refill':
            return super().step(action)
        if 'refill' not in self.get_legal_actions()['actions']:
            raise ValueError(f'Illegal action: {action}')
        day = self._g['day']
        amount = 25 - self._g['water']
        self._g['water'] = 25
        self._g['arrival'] = False
        self._g['extras'].append(f'绿洲取水 {amount} 份')
        return step_result(self.get_observation(), day, 'refill')


@lru_cache(maxsize=2048)
def next_step(terrain, start, destination):
    """First step along a minimum-day path, without preference for oases."""
    queue, seen = [(0, (start,))], set()
    while queue:
        cost, path = heappop(queue)
        pos = path[-1]
        if pos in seen:
            continue
        seen.add(pos)
        if pos == destination:
            return path[1] if len(path) > 1 else None
        for target in NEAR[pos]:
            if target not in seen:
                heappush(queue, (cost + (2 if terrain[target] == 'pass' else 1),
                                 path + (target,)))
    raise ValueError('destination unreachable')


def simulate_return(state, weather, drifts, mines):
    """Simulate a fixed number of mines, then return with drift and rerouting."""
    day, pos = state['day'], state['pos']
    food, water, gold = state['food'], state['water'], state['gold']
    terrain = tuple(state['map'])
    arrival = state['arrival']

    def consume(factor, where, when):
        nonlocal food, water
        sky = weather[when][region(where)]
        food -= factor * (2 if sky == 2 else 1)
        water -= factor * (3 if sky == 1 and not state['tent'] else 1)
        return food > 0 and water > 0

    for _ in range(mines):
        gold += 50
        if not consume(2, pos, day):
            return -10000
        if day + 1 > 35:
            return 0
        day += 1
        arrival = False
    while pos != 0:
        if arrival and water < 25:
            water = 25
        arrival = False
        target = next_step(terrain, pos, 0)
        if not state['compass'] and weather[day][region(target)] == 2:
            options = (target,) + NEAR[target]
            target = options[int(drifts[day] * len(options))]
        pos = target
        arrival = terrain[pos] == 'oasis'
        if not consume(1, pos, day):
            return -10000
        span = 2 if terrain[pos] == 'pass' else 1
        if day + span > 35:
            return 0
        day += span
    return state['money'] + gold * (100 - max(0, day - 29) * 10)


def plan(state, samples, random_seed=17):
    beliefs = Weather().predict(state, 0)
    rng = random.Random(random_seed)
    totals = [0] * 4
    for _ in range(samples):
        weather = _weather_paths(state, beliefs, rng)
        drifts = {day: rng.random() for day in range(state['day'], 36)}
        for count in range(4):
            totals[count] += simulate_return(state, weather, drifts, count)
    # Prefer returning immediately when estimated scores tie.
    return 'mine' if max(range(4), key=lambda n: totals[n]) else 'return'


class EquipmentAgent:
    def __init__(self, budget, equipment, samples=256):
        names = EQUIPMENT[equipment]
        pairs = (budget - sum(COST[x] for x in names)) // 35
        if pairs < 1:
            raise ValueError('not enough budget for equipment and supplies')
        self.pack = [(item, 1) for item in names] + [('food', pairs), ('water', pairs)]
        self.samples = samples
        self.returning = False

    def select_action(self, state):
        if state['day'] == 0:
            for item, count in self.pack:
                if state[item] < count:
                    return dict(action='buy', item=item, count=count - state[item])
            return dict(action='begin')
        if 'refill' in state['legal']['actions']:
            return dict(action='refill')
        if state['pos'] == 48 and not self.returning:
            if plan(state, self.samples) == 'mine':
                return dict(action='mine')
            self.returning = True
        if self.returning and state['pos'] == 0:
            return dict(action='settle')
        goal = 0 if self.returning else 48
        return dict(action='move', target=next_step(tuple(state['map']), state['pos'], goal))


def play(budget, equipment, seed, samples):
    env = OasisEnv()
    env.reset(seed, open=True)
    env._g['money'] = budget
    state = env.get_observation()
    agent = EquipmentAgent(budget, equipment, samples)
    reached, mines = False, 0
    for _ in range(200):
        action = agent.select_action(state)
        state, _, done, _ = env.step(action)
        mines += int(action['action'] == 'mine')
        reached |= state['pos'] == 48 and not done
        if done:
            return dict(budget=budget, equipment=equipment, seed=seed, score=state['score'],
                        reached_mine=int(reached), mining_days=mines, end=state['end'],
                        gold_returned=state['gold'] if state['end'] == '已结算' else 0)
    raise RuntimeError('game exceeded action limit')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seeds', type=int, default=100)
    parser.add_argument('--seed-start', type=int, default=0)
    parser.add_argument('--samples', type=int, default=256)
    parser.add_argument('--budget-min', type=int, default=1200)
    parser.add_argument('--budget-max', type=int, default=1800)
    parser.add_argument('--budget-step', type=int, default=25)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.seeds < 1 or args.samples < 1 or args.budget_step < 1 or args.budget_min < 535 or args.budget_max < args.budget_min:
        parser.error('invalid arguments')
    if args.output.exists():
        parser.error('output already exists')
    results = []
    for budget in range(args.budget_min, args.budget_max + 1, args.budget_step):
        for equipment in EQUIPMENT:
            rows = [play(budget, equipment, seed, args.samples)
                    for seed in range(args.seed_start, args.seed_start + args.seeds)]
            n = len(rows)
            results.append(dict(budget=budget, equipment=equipment,
                                food=(budget - sum(COST[x] for x in EQUIPMENT[equipment])) // 35,
                                episodes=n, mean_score=sum(r['score'] for r in rows) / n,
                                gold_settled=sum(r['gold_returned'] > 0 for r in rows),
                                reached_mine=sum(r['reached_mine'] for r in rows),
                                deaths=sum(r['end'] == '给养耗尽' for r in rows),
                                timeouts=sum(r['end'] == '超时未结算' for r in rows),
                                mean_mining_days=sum(r['mining_days'] for r in rows) / n))
        print(f'completed budget {budget}', flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=results[0])
        writer.writeheader()
        writer.writerows(results)


if __name__ == '__main__':
    main()
