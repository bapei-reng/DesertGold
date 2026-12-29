"""Evaluate initial cash with no village purchases or oasis refills.

This controlled experiment changes starting money and removes the food, water
and load limits in the offline environment. Time and weather rules remain.
The game itself and the shared experiment's purchases are unchanged.
Run: python -m ai.planning.initial_cash_experiment --seeds 100 --csv PATH
"""
import argparse
import csv
from functools import lru_cache
from heapq import heappop, heappush
from pathlib import Path

from ai import DesertGoldEnv
from ai.common import FixedAgent
from ai.env import CAP, NEAR, UNITS
from ai.planning.value import estimate_plans


@lru_cache(maxsize=1024)
def plain_route(board):
    """Shortest travel time, breaking ties by cell sequence, ignoring oases."""
    queue = [(0, (0,))]
    seen = set()
    while queue:
        cost, path = heappop(queue)
        pos = path[-1]
        if pos in seen:
            continue
        seen.add(pos)
        if pos == 48:
            return path
        for target in NEAR[pos]:
            if target not in seen:
                heappush(queue, (cost + (2 if board[target] == 'pass' else 1),
                                 path + (target,)))
    raise ValueError('no route to mine')


class UnlimitedLoadEnv(DesertGoldEnv):
    """Experiment-only rules for purchases and mining with no load limit.

    Refills are excluded from this experiment, so no refill action is exposed.
    """
    def get_legal_actions(self):
        legal = super().get_legal_actions()
        g = self._g
        if g['end']:
            return legal
        place = g['map'][g['pos']]
        rate = 2 if place == 'village' else 1
        for item, unit in UNITS.items():
            if place == 'base' or (place == 'village' and item in ('food', 'water')):
                affordable = g['money'] // (unit * rate)
                legal['buy'][item] = affordable if item in ('food', 'water') else min(affordable, CAP[item] - g[item])
        if 'refill' in legal['actions']:
            legal['actions'].remove('refill')
        if g['day'] and place == 'mine' and 'mine' not in legal['actions']:
            legal['actions'].append('mine')
        return legal


class NoSupplyAgent(FixedAgent):
    def __init__(self, budget, *, samples=256, max_mines=3, model_seed=17,
                 unlimited_load=True, strategy='planner'):
        super().__init__()
        # Buy one tent and compass, then maximize equal food/water quantities.
        # Each food/water pair costs 35. No food or water quantity limit.
        pairs = (budget - 500) // 35
        if not unlimited_load:
            pairs = min(pairs, 500 // 35)
        if pairs < 1:
            raise ValueError('budget cannot cover equipment and supplies')
        self.pack = (('tent', 1), ('compass', 1), ('food', pairs), ('water', pairs))
        self.samples, self.max_mines, self.model_seed = samples, max_mines, model_seed
        self.unlimited_load = unlimited_load
        if strategy not in ('planner', 'fixed1', 'fixed3'):
            raise ValueError('unknown strategy')
        self.strategy = strategy

    def choose_at_mine(self, state):
        if 'mine' not in state['legal']['actions']:
            return 'return'
        if self.strategy in ('fixed1', 'fixed3'):
            target = 50 if self.strategy == 'fixed1' else 150
            return 'mine' if state['gold'] < target else 'return'
        plans = estimate_plans(state, max_mines=self.max_mines, samples=self.samples,
                               seed=self.model_seed, allow_refill=False,
                               path=plain_route(tuple(state['map'])),
                               load_limit=None if self.unlimited_load else 1000)
        return 'mine' if max(plans, key=lambda n: plans[n].mean_score) else 'return'

    def select_action(self, state):
        if state['day'] == 0:
            for item, amount in self.pack:
                if state[item] < amount:
                    return dict(action='buy', item=item, count=amount - state[item])
            return dict(action='begin')
        if state['pos'] == 48:
            if self.choose_at_mine(state) == 'mine':
                return dict(action='mine')
            self.returning = True
        if self.returning and state['pos'] == 0:
            return dict(action='settle')
        path = plain_route(tuple(state['map']))
        index = path.index(state['pos'])
        return dict(action='move', target=path[index - 1 if self.returning else index + 1])


def play(budget, seed, *, samples=256, unlimited_load=True, strategy='planner'):
    env = UnlimitedLoadEnv() if unlimited_load else DesertGoldEnv()
    state = env.reset(seed, open=True)
    # Only the experiment harness edits initial cash. The agent sees observations.
    env._g['money'] = budget
    state = env.get_observation()
    agent = NoSupplyAgent(budget, samples=samples, unlimited_load=unlimited_load,
                          strategy=strategy)
    agent.reset()
    reached = False
    for _ in range(200):
        state, _, done, _ = env.step(agent.select_action(state))
        reached |= state['pos'] == 48 and not done
        if done:
            return dict(score=state['score'], end=state['end'], reached_mine=reached,
                        gold=state['gold'] if state['end'] == '已结算' else 0)
    raise RuntimeError('game exceeded the action limit')


def experiment(seeds, samples, unlimited_load=True, strategies=('planner', 'fixed1', 'fixed3'),
               budgets=range(1000, 2001, 25)):
    rows = []
    for budget in budgets:
        for strategy in strategies:
            outcomes = [play(budget, seed, samples=samples, unlimited_load=unlimited_load,
                             strategy=strategy) for seed in seeds]
            n = len(outcomes)
            agent = NoSupplyAgent(budget, samples=samples, unlimited_load=unlimited_load,
                                  strategy=strategy)
            rows.append(dict(budget=budget, strategy=strategy, food=agent.pack[2][1], water=agent.pack[3][1],
                             episodes=n, mean_score=sum(o['score'] for o in outcomes) / n,
                             reached_mine=sum(o['reached_mine'] for o in outcomes),
                             gold_settled=sum(o['gold'] > 0 for o in outcomes),
                             deaths=sum(o['end'] == '给养耗尽' for o in outcomes),
                             timeouts=sum(o['end'] == '超时未结算' for o in outcomes)))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seeds', type=int, default=100, help='number of game seeds')
    parser.add_argument('--seed-start', type=int, default=0, help='first game seed')
    parser.add_argument('--budget-min', type=int, default=1000)
    parser.add_argument('--budget-max', type=int, default=2000)
    parser.add_argument('--budget-step', type=int, default=25)
    parser.add_argument('--samples', type=int, default=256, help='weather samples per mining decision')
    parser.add_argument('--bounded-load', action='store_true', help='retain the original 1000-pound load limit')
    parser.add_argument('--csv', type=Path, help='write new summary CSV without overwriting')
    args = parser.parse_args()
    if (args.seeds < 1 or args.samples < 1 or args.budget_step < 1 or
            args.budget_min < 535 or args.budget_max < args.budget_min):
        parser.error('invalid seed count, sample count or budget range')
    if args.csv and args.csv.exists():
        parser.error('CSV already exists; choose another name')
    rows = experiment(range(args.seed_start, args.seed_start + args.seeds), args.samples,
                      unlimited_load=not args.bounded_load,
                      budgets=range(args.budget_min, args.budget_max + 1, args.budget_step))
    for row in rows:
        print(' '.join(f'{key}={value}' for key, value in row.items()))
    if args.csv:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        with args.csv.open('x', newline='', encoding='utf-8') as file:
            writer = csv.DictWriter(file, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)


if __name__ == '__main__':
    main()
