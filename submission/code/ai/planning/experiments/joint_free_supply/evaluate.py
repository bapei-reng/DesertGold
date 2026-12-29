"""Evaluate the free-purchase / route planning extension under balanced rules.

This experiment is intentionally separate from the fixed-condition mine-decision
experiment in ``ai/planning/experiments/balanced_mining``.  Day-0 packs, path
choice, tents, village supply purchases and oasis refills are all selected by
the planner.  Only public day-0 information is shown to the planner.
"""
import argparse
import csv
import json
import time
from pathlib import Path
from statistics import mean

from ai import DesertGoldEnv
from ai.planning.joint import simulate_joint
from ai.planning.joint_agent import JointAgent
from ai.planning.rules import PlanningRules

OUTCOMES = {'已结算': 'settled', '给养耗尽': 'death', '超时未结算': 'timeout'}


def play(seed, *, name, split, samples, pre_samples, top, max_mines,
         model_seed, zf, zw, tents):
    env = DesertGoldEnv()
    state = env.reset(seed, open=True, rules='balanced')
    terrain = tuple(state['map'])
    starting_money = state['money']
    agent = JointAgent(samples=samples, max_mines=max_mines, seed=model_seed,
                       pre_samples=pre_samples, top=top, zf=zf, zw=zw,
                       tents=tuple(tents))
    agent.reset()
    reached = False
    mining_days = 0
    steps = 0
    elapsed_ns = 0
    for _ in range(500):
        started = time.perf_counter_ns()
        action = agent.select_action(state)
        elapsed_ns += time.perf_counter_ns() - started
        state, _, done, _ = env.step(action)
        steps += 1
        mining_days += int(action['action'] == 'mine')
        reached |= state['pos'] == 48 and not done
        if done:
            break
    else:
        raise RuntimeError('game exceeded 500 actions')

    outcome = OUTCOMES[state['end']]
    plan = agent.plan
    if plan is not None:
        simulated = simulate_joint(terrain, env._days, plan, PlanningRules.balanced(),
                                   starting_money)
        if simulated != (state['score'], outcome):
            raise RuntimeError(f'planner simulation mismatch for seed {seed}: '
                               f'{simulated} != {(state["score"], outcome)}')
    stats = agent.plan_stats
    path = tuple(plan.path) if plan is not None else ()
    row = dict(
        agent=name, split=split, seed=seed, open=True, score=state['score'],
        end=state['end'], day=state['day'], reached_mine=int(reached),
        gold_returned=state['gold'] if outcome == 'settled' else 0,
        steps=steps, decision_ns=elapsed_ns,
        outcome=outcome, mining_days=mining_days, food=state['food'],
        water=state['water'], plan_path='-'.join(str(pos) for pos in path),
        plan_mines=plan.mines if plan is not None else '',
        plan_tent=plan.tent if plan is not None else '',
        plan_food=plan.food if plan is not None else '',
        plan_water=plan.water if plan is not None else '',
        plan_compass=plan.compass if plan is not None else '',
        plan_zf=plan.zf if plan is not None else '',
        plan_zw=plan.zw if plan is not None else '',
        plan_count=stats.get('plans', 0), plan_time_ms=stats.get('time_ms', 0.0),
        plan_best_mean=stats.get('best_mean'),
        fallback=int(agent.failed),
        via_village=int(plan is not None and any(terrain[pos] == 'village' for pos in path)),
        via_oasis=int(plan is not None and any(terrain[pos] == 'oasis' for pos in path)),
        path_len=len(path) if plan is not None else 0)
    plan_row = dict(
        agent=name, split=split, seed=seed,
        path=row['plan_path'], mines=row['plan_mines'], tent=row['plan_tent'],
        food=row['plan_food'], water=row['plan_water'],
        compass=row['plan_compass'], zf=row['plan_zf'], zw=row['plan_zw'],
        plan_count=row['plan_count'], plan_time_ms=row['plan_time_ms'],
        best_mean=row['plan_best_mean'], fallback=row['fallback'])
    return row, plan_row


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
    parser.add_argument('--samples', type=int, default=64)
    parser.add_argument('--pre-samples', type=int, default=8)
    parser.add_argument('--top', type=int, default=32)
    parser.add_argument('--max-mines', type=int, default=6)
    parser.add_argument('--model-seed', type=int, default=17)
    parser.add_argument('--zf', type=float, default=2.0)
    parser.add_argument('--zw', type=float, default=2.0)
    parser.add_argument('--tents', type=int, nargs='+', default=[0, 1])
    parser.add_argument('--name', default='b-joint-free-v1')
    parser.add_argument('--split', default='development')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.seeds < 1 or args.samples < 1 or args.pre_samples < 1 or args.top < 1:
        parser.error('seeds, samples, pre-samples and top must be positive')
    if args.max_mines < 0:
        parser.error('max-mines must be nonnegative')
    if any(tent not in (0, 1) for tent in args.tents):
        parser.error('tents must contain only 0 and 1')
    if args.out.exists():
        parser.error('output directory already exists')
    args.out.mkdir(parents=True)

    rows, plan_rows = [], []
    for seed in range(args.seed_start, args.seed_start + args.seeds):
        row, plan_row = play(
            seed, name=args.name, split=args.split, samples=args.samples,
            pre_samples=args.pre_samples, top=args.top, max_mines=args.max_mines,
            model_seed=args.model_seed, zf=args.zf, zw=args.zw,
            tents=args.tents)
        rows.append(row)
        plan_rows.append(plan_row)

    n = len(rows)
    planned = [r for r in rows if not r['fallback']]
    summary = dict(
        agent=args.name, split=args.split, rules='balanced',
        purchase='free: day-0 pack chosen by planner',
        route='free: direct or via villages/oases, chosen by planner',
        weather='hidden; public transition matrix only',
        method='joint_free_supply', model_seed=args.model_seed,
        seed_start=args.seed_start, episodes=n, samples=args.samples,
        pre_samples=args.pre_samples, top=args.top, max_mines=args.max_mines,
        zf=args.zf, zw=args.zw, tents=list(args.tents),
        mean_score=mean(r['score'] for r in rows),
        gold_rate=sum(r['gold_returned'] > 0 for r in rows) / n,
        empty_rate=sum(r['end'] == '已结算' and not r['gold_returned'] for r in rows) / n,
        death_rate=sum(r['end'] == '给养耗尽' for r in rows) / n,
        timeout_rate=sum(r['end'] == '超时未结算' for r in rows) / n,
        reached_rate=sum(r['reached_mine'] for r in rows) / n,
        death_before_mine=sum(r['end'] == '给养耗尽' and not r['reached_mine'] for r in rows),
        mean_mining_days=mean(r['mining_days'] for r in rows),
        mean_planning_ms=mean(r['plan_time_ms'] for r in rows),
        mean_decision_ms=sum(r['decision_ns'] for r in rows) / n / 1e6,
        mean_step_decision_ms=(sum(r['decision_ns'] for r in rows) /
                               max(1, sum(r['steps'] for r in rows)) / 1e6),
        mean_plan_count=mean(r['plan_count'] for r in rows),
        fallback_rate=sum(r['fallback'] for r in rows) / n,
        tent_rate=sum(r['plan_tent'] == 1 for r in rows) / n,
        via_village_rate=sum(r['via_village'] for r in rows) / n,
        via_oasis_rate=sum(r['via_oasis'] for r in rows) / n,
        mean_path_len=mean(r['path_len'] for r in rows),
        mean_planned_mines=(mean(r['plan_mines'] for r in planned) if planned else None),
        mean_planned_food=(mean(r['plan_food'] for r in planned) if planned else None),
        mean_planned_water=(mean(r['plan_water'] for r in planned) if planned else None))
    write_csv(args.out / 'episodes.csv', rows)
    write_csv(args.out / 'plans.csv', plan_rows)
    (args.out / 'summary.json').write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
