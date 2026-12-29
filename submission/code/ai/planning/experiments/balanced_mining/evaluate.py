"""Run reproducible full-game tests of the balanced-rule mining policy."""
import argparse
import csv
import json
import time
from pathlib import Path
from statistics import mean

from ai import DesertGoldEnv
from ai.planning.agent import Agent


def play(seed, samples, horizon, method):
    env = DesertGoldEnv()
    state = env.reset(seed, open=True, rules='balanced')
    agent = Agent(samples=samples, max_mines=horizon, seed=17, method=method)
    agent.reset()
    reached = False
    decisions = []
    mining_days = 0
    elapsed_ns = 0
    for step in range(1, 201):
        before = state
        at_decision = before['pos'] == 48 and not agent.returning and 'mine' in before['legal']['actions']
        started = time.perf_counter_ns()
        action = agent.select_action(before)
        if at_decision:
            elapsed_ns += time.perf_counter_ns() - started
            record = dict(seed=seed, day=before['day'], food=before['food'],
                          water=before['water'], gold=before['gold'],
                          choice='mine' if action['action'] == 'mine' else 'return')
            for count, value in agent.last_estimates.items():
                record[f'score_{count}'] = value.mean_score
            decisions.append(record)
        state, _, done, _ = env.step(action)
        mining_days += int(action['action'] == 'mine')
        reached |= state['pos'] == 48 and not done
        if done:
            return dict(seed=seed, score=state['score'], end=state['end'],
                        day=state['day'], reached_mine=int(reached),
                        mining_days=mining_days,
                        gold_returned=state['gold'] if state['end'] == '已结算' else 0,
                        food=state['food'], water=state['water'],
                        decision_count=len(decisions), decision_ns=elapsed_ns), decisions
    raise RuntimeError('game exceeded 200 actions')


def write_csv(path, rows):
    if not rows:
        return
    with path.open('x', encoding='utf-8', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed-start', type=int, default=0)
    parser.add_argument('--seeds', type=int, default=100)
    parser.add_argument('--samples', type=int, default=256)
    parser.add_argument('--horizon', type=int, default=3)
    parser.add_argument('--method', choices=('fixed', 'adaptive'), default='fixed')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if min(args.seeds, args.samples, args.horizon) < 1:
        parser.error('seeds, samples, horizon must be positive')
    if args.out.exists():
        parser.error('output directory already exists')
    args.out.mkdir(parents=True)
    rows, decisions = [], []
    for seed in range(args.seed_start, args.seed_start + args.seeds):
        row, trace = play(seed, args.samples, args.horizon, args.method)
        rows.append(row)
        decisions.extend(trace)
    n = len(rows)
    death_before = sum(r['end'] == '给养耗尽' and not r['reached_mine'] for r in rows)
    count = sum(r['decision_count'] for r in rows)
    summary = dict(rules='balanced', purchase='food=40,water=20,compass=1,tent=0',
                   model_seed=17, seed_start=args.seed_start, episodes=n,
                   samples=args.samples, horizon=args.horizon, method=args.method,
                   mean_score=mean(r['score'] for r in rows),
                   gold_rate=sum(r['gold_returned'] > 0 for r in rows) / n,
                   empty_rate=sum(r['end'] == '已结算' and not r['gold_returned'] for r in rows) / n,
                   death_rate=sum(r['end'] == '给养耗尽' for r in rows) / n,
                   timeout_rate=sum(r['end'] == '超时未结算' for r in rows) / n,
                   reached_rate=sum(r['reached_mine'] for r in rows) / n,
                   death_before_mine=death_before,
                   mean_mining_days=mean(r['mining_days'] for r in rows),
                   mean_mine_decision_ms=sum(r['decision_ns'] for r in rows) / count / 1e6 if count else None)
    write_csv(args.out / 'episodes.csv', rows)
    write_csv(args.out / 'decisions.csv', decisions)
    (args.out / 'summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
