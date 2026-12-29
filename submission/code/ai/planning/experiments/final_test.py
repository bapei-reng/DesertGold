"""Run frozen final-test episodes with full trajectory and decision logging.

The raw artifacts written here are exported into ``results/planning`` by
``ai.planning.experiments.final_export``.  This runner only records the
official planning policies under the frozen balanced rules; it does not tune
or select anything using the test seeds.
"""
import argparse
import csv
import gzip
import json
import platform
import shlex
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from ai import DesertGoldEnv
from ai.planning.agent import Agent
from ai.planning.joint_agent import JointAgent
from ai.planning.weather import Weather
from ai.splits import SPLITS

ROOT = Path(__file__).resolve().parents[3]
OUTCOMES = {'已结算': 'settled', '给养耗尽': 'death', '超时未结算': 'timeout'}

EPISODE_FIELDS = ['agent', 'split', 'seed', 'open', 'score', 'day', 'end',
                  'reached_mine', 'steps', 'gold_returned', 'decision_ns']
DETAIL_FIELDS = ['run_id', 'split', 'open', 'seed', 'arrival_day', 'mining_count',
                 'return_day', 'settlement_day', 'remaining_food', 'remaining_water',
                 'remaining_money', 'gold_held', 'failure_pos', 'failure_resource']
PLAN_FIELDS = ['run_id', 'agent', 'split', 'open', 'seed', 'path', 'mines',
               'tent', 'food', 'water', 'compass', 'zf', 'zw', 'plan_count',
               'plan_time_ms', 'best_mean', 'fallback', 'via_village',
               'via_oasis', 'path_len']

RULES = {
    'name': 'balanced',
    'starting_cash': 1100,
    'prices': {'food': 10, 'water': 25, 'tent': 150, 'compass': 60},
    'weights': {'food': 10, 'water': 25, 'tent': 140, 'compass': 40},
    'gold_price': '100 - 10 * max(0, day - 29)',
    'death_score': -10000,
    'timeout_score': 0,
}

FIXED_EVALUATION = {
    'pack': 'food=40,water=20,compass=1,tent=0',
    'route_rule': 'public fixed shortest route; equal-day ties visit more oases then lexicographic; return along the same route',
    'refill_rule': 'refill immediately at an oasis when legal',
    'decision_scope': 'at the mine choose mine or return; after mine, re-decide at the new state',
    'timing_scope': 'sum of select_action nanoseconds per episode; mean_decision_ms in summary divides by all steps',
}

JOINT_EVALUATION = {
    'pack': 'free day-0 purchase chosen by the planner under balanced prices',
    'route_rule': 'day-0 path via at most two villages/oases chosen by the planner; return along the same path',
    'refill_rule': 'oasis refill when legal; village food/water purchase at twice base price by the plan rule',
    'decision_scope': 'day-0 plan jointly chooses purchase, tent, route and mine count; execution is fixed after day 0',
    'timing_scope': 'sum of select_action nanoseconds per episode; mean_decision_ms in summary divides by all steps',
}

VARIANTS = {
    'fixed': {
        'agent': 'b-planning-v1',
        'variant': 'fixed-samples-256',
        'run_id': 'b-planning-v1-r17-open-test',
        'description': 'fixed-condition planning policy, Monte Carlo fixed-return comparison',
        'config': {'class': 'ai.planning.agent.Agent', 'method': 'fixed',
                   'samples': 256, 'max_mines': 3, 'model_seed': 17},
        'validation': {'split': 'validation', 'seed_first': 1000000,
                       'seed_last': 1000999, 'episodes': 1000,
                       'mean_score': -2813.30, 'death_rate': 0.520,
                       'source': 'ai/planning/experiments/balanced_mining/results/baseline_validation_1000/summary.json'},
        'evaluation': FIXED_EVALUATION,
    },
    'adaptive': {
        'agent': 'b-planning-adaptive-v1',
        'variant': 'adaptive-samples-256',
        'run_id': 'b-planning-adaptive-v1-r17-open-test',
        'description': 'fixed-condition planning policy with weather-conditioned adaptive continuation',
        'config': {'class': 'ai.planning.agent.Agent', 'method': 'adaptive',
                   'samples': 256, 'max_mines': 3, 'model_seed': 17},
        'validation': {'split': 'validation', 'seed_first': 1000000,
                       'seed_last': 1000999, 'episodes': 1000,
                       'mean_score': -2817.80, 'death_rate': 0.520,
                       'source': 'ai/planning/experiments/balanced_mining/results/adaptive_validation_1000/summary.json'},
        'evaluation': FIXED_EVALUATION,
    },
    's1024': {
        'agent': 'b-planning-s1024-v1',
        'variant': 'fixed-samples-1024',
        'run_id': 'b-planning-s1024-v1-r17-open-test',
        'description': 'fixed-condition planning policy with 1024 Monte Carlo samples',
        'config': {'class': 'ai.planning.agent.Agent', 'method': 'fixed',
                   'samples': 1024, 'max_mines': 3, 'model_seed': 17},
        'validation': {'split': 'validation', 'seed_first': 1000000,
                       'seed_last': 1000999, 'episodes': 1000,
                       'mean_score': -2801.16, 'death_rate': 0.519,
                       'source': 'ai/planning/experiments/balanced_mining/results/sample1024_validation_1000/summary.json'},
        'evaluation': FIXED_EVALUATION,
    },
    'joint': {
        'agent': 'b-joint-free-v1',
        'variant': 'joint-free-samples-64',
        'run_id': 'b-joint-free-v1-r17-open-test',
        'description': 'separate free-purchase/route extension under balanced rules',
        'config': {'class': 'ai.planning.joint_agent.JointAgent',
                   'samples': 64, 'pre_samples': 8, 'top': 32,
                   'max_mines': 6, 'model_seed': 17, 'zf': 2.0, 'zw': 2.0,
                   'tents': [0, 1]},
        'validation': {'split': 'validation', 'seed_first': 1000000,
                       'seed_last': 1000999, 'episodes': 1000,
                       'mean_score': 6324.76, 'death_rate': 0.139,
                       'source': 'ai/planning/experiments/joint_free_supply/results/free_supply_validation_1000/summary.json'},
        'evaluation': JOINT_EVALUATION,
    },
}


def make_agent(variant):
    if variant == 'fixed':
        return Agent(samples=256, max_mines=3, seed=17, method='fixed')
    if variant == 'adaptive':
        return Agent(samples=256, max_mines=3, seed=17, method='adaptive')
    if variant == 's1024':
        return Agent(samples=1024, max_mines=3, seed=17, method='fixed')
    if variant == 'joint':
        return JointAgent(samples=64, max_mines=6, seed=17,
                          pre_samples=8, top=32, zf=2.0, zw=2.0, tents=(0, 1))
    raise ValueError(f'unknown variant: {variant}')


def _snapshot(state):
    return {name: state[name] for name in
            ('day', 'pos', 'region', 'weather', 'food', 'water', 'gold', 'money',
             'tent', 'compass', 'load', 'price', 'arrival')}


def _legal(state):
    return {'moves': list(state['legal']['moves']),
            'actions': list(state['legal']['actions']),
            'buy': dict(state['legal']['buy'])}


def _plan_record(agent, *, run_id, agent_label, split, open_, seed, terrain):
    if not hasattr(agent, 'plan'):
        return None
    plan = agent.plan
    stats = agent.plan_stats
    path = tuple(plan.path) if plan is not None else ()
    return {
        'run_id': run_id, 'agent': agent_label, 'split': split, 'open': open_,
        'seed': seed, 'path': '-'.join(str(pos) for pos in path),
        'mines': plan.mines if plan is not None else '',
        'tent': plan.tent if plan is not None else '',
        'food': plan.food if plan is not None else '',
        'water': plan.water if plan is not None else '',
        'compass': plan.compass if plan is not None else '',
        'zf': plan.zf if plan is not None else '',
        'zw': plan.zw if plan is not None else '',
        'plan_count': stats.get('plans', 0),
        'plan_time_ms': stats.get('time_ms', 0.0),
        'best_mean': stats.get('best_mean'),
        'fallback': int(agent.failed),
        'via_village': int(plan is not None and
                           any(terrain[pos] == 'village' for pos in path)),
        'via_oasis': int(plan is not None and
                         any(terrain[pos] == 'oasis' for pos in path)),
        'path_len': len(path) if plan is not None else 0,
    }


def _estimate_plan(estimate, k):
    return {
        'k': k, 'expected_score': estimate.mean_score,
        'failure_probability': estimate.death_rate,
        'timeout_probability': estimate.timeout_rate,
        'settlement_probability': estimate.settlement_rate,
        'standard_error': estimate.standard_error, 'samples': estimate.samples,
        'expected_food_used': None, 'expected_water_used': None,
        'expected_settlement_day': None,
    }


def _decision_record(agent, *, run_id, split, open_, seed, step_index, before,
                     action):
    mine_legal = 'mine' in before['legal']['actions']
    choices = ['mine', 'return'] if mine_legal else ['return']
    choice = 'mine' if action['action'] == 'mine' else 'return'
    forced = not mine_legal

    estimates = None
    method = None
    samples = None
    fallback = False
    if isinstance(agent, JointAgent):
        if agent.failed and agent._fallback is not None:
            fallback_agent = agent._fallback
            estimates = getattr(fallback_agent, 'last_estimates', None)
            method = getattr(fallback_agent, 'method', 'fixed')
            samples = getattr(fallback_agent, 'samples', None)
            fallback = True
    else:
        estimates = getattr(agent, 'last_estimates', None)
        method = getattr(agent, 'method', 'fixed')
        samples = getattr(agent, 'samples', None)

    value_return = value_mine = value_unit = None
    diagnostics = {}
    if forced:
        diagnostics['forced_reason'] = 'mining_not_legal'
    elif estimates:
        return_estimate = estimates.get(0)
        mine_keys = [k for k in estimates if isinstance(k, int) and k > 0]
        best_mine = None
        if mine_keys:
            best_mine = max(mine_keys, key=lambda k: estimates[k].mean_score)
        if return_estimate is not None:
            value_return = return_estimate.mean_score
        if best_mine is not None:
            value_mine = estimates[best_mine].mean_score
        value_unit = 'mean final score (raw game points)'
        value_method = ('monte_carlo_fixed_return' if method == 'fixed' else
                        'monte_carlo_adaptive_crossfit')
        if fallback:
            value_method = 'fallback_' + value_method
        try:
            weather_probs = Weather().predict(before, horizon=0)
        except (KeyError, ValueError):
            weather_probs = None
        diagnostics.update({
            'forecast_method': 'public_matrix_marginal',
            'forecast_horizon': 0,
            'weather_probs': weather_probs,
            'value_method': value_method,
            'followup_policy': (
                'after mine, re-decide at the new mine state; each candidate k '
                'means k additional mines then a fixed return'
                if method == 'fixed' else
                'after mine, choose a weather-conditioned continuation learned '
                'from one cross-fit half and evaluated on the other'),
            'simulation_budget': samples,
            'plans': {
                'mine': _estimate_plan(estimates[best_mine], best_mine)
                if best_mine is not None else None,
                'return': _estimate_plan(return_estimate, 0)
                if return_estimate is not None else None,
            },
            'candidates': [
                _estimate_plan(estimates[k], k) for k in sorted(estimates)
            ],
            'fallback': fallback,
        })
    else:
        diagnostics.update({
            'forecast_method': 'public_matrix_marginal',
            'forecast_horizon': 35,
            'weather_probs': None,
            'value_method': 'day0_joint_plan_monte_carlo',
            'followup_policy': (
                'execute the frozen day-0 plan; no mine-time re-optimization'),
            'simulation_budget': getattr(agent, 'samples', None),
            'pre_samples': getattr(agent, 'pre_samples', None),
            'top': getattr(agent, 'top', None),
            'zf': getattr(agent, 'zf', None),
            'zw': getattr(agent, 'zw', None),
            'tents': list(getattr(agent, 'tents', ())),
            'plans': {'mine': None, 'return': None},
            'fallback': bool(getattr(agent, 'failed', False)),
        })
        plan = getattr(agent, 'plan', None)
        if plan is not None:
            stats = getattr(agent, 'plan_stats', {})
            diagnostics['plan'] = {
                'path': list(plan.path), 'mines': plan.mines,
                'tent': plan.tent, 'food': plan.food, 'water': plan.water,
                'compass': plan.compass, 'zf': plan.zf, 'zw': plan.zw,
                'plan_count': stats.get('plans', 0),
                'plan_time_ms': stats.get('time_ms', 0.0),
                'best_mean': stats.get('best_mean'),
            }
    return {
        'run_id': run_id, 'split': split, 'open': open_, 'seed': seed,
        'step_index': step_index, 'day': before['day'], 'pos': before['pos'],
        'food': before['food'], 'water': before['water'], 'gold': before['gold'],
        'weather': before['weather'], 'choices': choices, 'choice': choice,
        'forced': forced, 'value_mine': value_mine, 'value_return': value_return,
        'value_unit': value_unit, 'diagnostics': diagnostics,
    }


def play(seed, agent, *, run_id, agent_label, split, open_=True, rules='balanced'):
    """Play one complete episode and return its formal-compatible records."""
    env = DesertGoldEnv()
    state = env.reset(seed, open=open_, rules=rules)
    terrain = tuple(state['map'])
    agent.reset()
    reached = False
    arrival_day = None
    return_day = None
    settlement_day = None
    mining_count = 0
    steps = 0
    elapsed_ns = 0
    returned_from_mine = False
    decisions = []
    trajectories = []
    for step_index in range(1, 201):
        before = state
        at_mine = (before['pos'] == 48 and before['day'] > 0
                   and not before['end'] and not returned_from_mine)
        started = time.perf_counter_ns()
        action = agent.select_action(before)
        decision_ns = time.perf_counter_ns() - started
        elapsed_ns += decision_ns
        if at_mine:
            decisions.append(_decision_record(
                agent, run_id=run_id, split=split, open_=open_, seed=seed,
                step_index=step_index, before=before, action=action))
        state, reward, done, info = env.step(action)
        steps = step_index
        if action['action'] == 'mine':
            mining_count += 1
        if state['pos'] == 48 and not done and arrival_day is None:
            arrival_day = state['day']
        if at_mine and action['action'] != 'mine':
            if return_day is None:
                return_day = before['day']
            returned_from_mine = True
        if action['action'] == 'settle' and settlement_day is None:
            settlement_day = before['day']
        landing_weather = (state['history'][-1]['weather']
                           if action['action'] in ('move', 'stay', 'mine') else None)
        trajectories.append({
            'run_id': run_id, 'split': split, 'open': open_, 'seed': seed,
            'step_index': step_index, 'before': _snapshot(before),
            'legal': _legal(before), 'action': dict(action),
            'after': _snapshot(state), 'landing_weather': landing_weather,
            'span': info['span'], 'day_delta': info['day_delta'],
            'reward': reward, 'done': done, 'end': state['end'],
            'score': state['score'], 'decision_ns': decision_ns,
        })
        reached |= state['pos'] == 48 and not done
        if done:
            break
    else:
        raise RuntimeError(f'game exceeded 200 actions for seed {seed}')

    outcome = OUTCOMES[state['end']]
    if state['end'] == '给养耗尽':
        if state['food'] == 0 and state['water'] == 0:
            failure_resource = 'both'
        elif state['food'] == 0:
            failure_resource = 'food'
        elif state['water'] == 0:
            failure_resource = 'water'
        else:
            failure_resource = 'unknown'
        failure_pos = state['pos']
    else:
        failure_resource = ''
        failure_pos = ''

    episode = {
        'agent': agent_label, 'split': split, 'seed': seed, 'open': open_,
        'score': state['score'], 'day': state['day'], 'end': state['end'],
        'reached_mine': bool(reached), 'steps': steps,
        'gold_returned': state['gold'] if outcome == 'settled' else 0,
        'decision_ns': elapsed_ns,
    }
    details = {
        'run_id': run_id, 'split': split, 'open': open_, 'seed': seed,
        'arrival_day': arrival_day if arrival_day is not None else '',
        'mining_count': mining_count,
        'return_day': return_day if return_day is not None else '',
        'settlement_day': settlement_day if settlement_day is not None else '',
        'remaining_food': state['food'], 'remaining_water': state['water'],
        'remaining_money': state['money'], 'gold_held': state['gold'],
        'failure_pos': failure_pos, 'failure_resource': failure_resource,
    }
    plan_row = _plan_record(agent, run_id=run_id, agent_label=agent_label,
                            split=split, open_=open_, seed=seed, terrain=terrain)
    return {'episode': episode, 'details': details, 'decisions': decisions,
            'trajectories': trajectories, 'plan': plan_row}


def _write_csv(path, rows, fieldnames):
    with path.open('x', encoding='utf-8', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _write_jsonl_gz(path, rows):
    with gzip.open(path, 'xt', encoding='utf-8') as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + '\n')


def _git(*args):
    result = subprocess.run(['git', *args], cwd=ROOT, capture_output=True,
                            text=True, check=False)
    if result.returncode:
        return None
    return result.stdout.strip()


def _environment():
    return {
        'python_version': sys.version.replace('\n', ' '),
        'dependencies': {'python': platform.python_version(),
                         'third_party': 'none (standard library only)'},
        'os': platform.platform(),
        'cpu': f'{platform.machine()} ({__import__("os").cpu_count()} logical CPUs)',
        'gpu': None,
    }


def _summary(rows, elapsed_seconds):
    n = len(rows)
    arrived = [row for row in rows if row['reached_mine']]
    steps = sum(row['steps'] for row in rows)
    return {
        'agent': rows[0]['agent'], 'split': rows[0]['split'],
        'open': rows[0]['open'],
        'episodes_per_sec': n / elapsed_seconds if elapsed_seconds else None,
        'episodes': n,
        'mean_score': mean(row['score'] for row in rows),
        'mine_count': len(arrived), 'mine_rate': len(arrived) / n,
        'mean_score_given_mine': (mean(row['score'] for row in arrived)
                                  if arrived else None),
        'gold_rate': sum(row['gold_returned'] > 0 for row in rows) / n,
        'empty_rate': sum(row['end'] == '已结算' and not row['gold_returned']
                          for row in rows) / n,
        'death_rate': sum(row['end'] == '给养耗尽' for row in rows) / n,
        'timeout_rate': sum(row['end'] == '超时未结算' for row in rows) / n,
        'mean_decision_ms': sum(row['decision_ns'] for row in rows) / steps / 1e6,
    }


def _run_stats(episode_rows, detail_rows, plan_rows):
    n = len(episode_rows)
    stats = {
        'mean_episode_decision_ms': sum(row['decision_ns'] for row in episode_rows) / n / 1e6,
        'mean_mining_count': mean(row['mining_count'] for row in detail_rows),
        'death_before_mine': sum(row['end'] == '给养耗尽' and not row['reached_mine']
                                 for row in episode_rows),
        'settled_count': sum(row['end'] == '已结算' for row in episode_rows),
        'mean_gold_returned': mean(row['gold_returned'] for row in episode_rows),
        'mean_features': {
            'arrival_day': [row['arrival_day'] for row in detail_rows
                            if row['arrival_day'] != ''],
            'return_day': [row['return_day'] for row in detail_rows
                           if row['return_day'] != ''],
            'settlement_day': [row['settlement_day'] for row in detail_rows
                               if row['settlement_day'] != ''],
        },
    }
    for name in ('arrival_day', 'return_day', 'settlement_day'):
        values = stats['mean_features'][name]
        stats[f'mean_{name}'] = mean(values) if values else None
    stats.pop('mean_features')
    if plan_rows:
        plans = [row for row in plan_rows if not row['fallback']]
        stats.update({
            'fallback_rate': sum(row['fallback'] for row in plan_rows) / n,
            'tent_rate': sum(row['tent'] == 1 for row in plan_rows) / n,
            'via_village_rate': sum(row['via_village'] for row in plan_rows) / n,
            'via_oasis_rate': sum(row['via_oasis'] for row in plan_rows) / n,
            'mean_planning_ms': mean(row['plan_time_ms'] for row in plan_rows),
            'mean_path_len': mean(row['path_len'] for row in plan_rows),
            'mean_planned_mines': (mean(row['mines'] for row in plans)
                                   if plans else None),
            'mean_planned_food': (mean(row['food'] for row in plans)
                                  if plans else None),
            'mean_planned_water': (mean(row['water'] for row in plans)
                                   if plans else None),
            'mean_plan_count': mean(row['plan_count'] for row in plan_rows),
        })
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--variant', choices=tuple(VARIANTS), required=True)
    parser.add_argument('--split', choices=tuple(SPLITS), default='test')
    parser.add_argument('--seed-start', type=int)
    parser.add_argument('--seeds', type=int)
    parser.add_argument('--run-id')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()

    seeds = SPLITS[args.split]
    if args.seed_start is None:
        args.seed_start = seeds.start
    if args.seeds is None:
        args.seeds = 500 if args.split == 'test' else len(seeds)
    seed_last = args.seed_start + args.seeds - 1
    if args.seeds < 1 or args.seed_start < seeds.start or seed_last >= seeds.stop:
        parser.error('seed range must fit the selected split')
    if args.out.exists():
        parser.error('output directory already exists')

    info = VARIANTS[args.variant]
    run_id = args.run_id or info['run_id']
    command = ' '.join(shlex.quote(part) for part in
                       [sys.executable, '-m', 'ai.planning.experiments.final_test',
                        *sys.argv[1:]])
    started_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
    source_commit = _git('rev-parse', 'HEAD')
    rules_commit = _git('rev-parse', 'c61cc8f')
    dirty_tree = bool(_git('status', '--porcelain', '--untracked-files=no'))
    environment = _environment()
    args.out.mkdir(parents=True)

    episode_rows, detail_rows, decision_rows, trajectory_rows, plan_rows = [], [], [], [], []
    evaluation_started = time.perf_counter()
    for seed in range(args.seed_start, seed_last + 1):
        result = play(seed, make_agent(args.variant), run_id=run_id,
                      agent_label=info['agent'], split=args.split)
        episode_rows.append(result['episode'])
        detail_rows.append(result['details'])
        decision_rows.extend(result['decisions'])
        trajectory_rows.extend(result['trajectories'])
        if result['plan'] is not None:
            plan_rows.append(result['plan'])
        if (seed - args.seed_start + 1) % 100 == 0:
            print(f'{args.variant}: {seed - args.seed_start + 1}/{args.seeds}',
                  file=sys.stderr, flush=True)

    elapsed_seconds = time.perf_counter() - evaluation_started
    finished_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
    summary = _summary(episode_rows, elapsed_seconds)
    stats = _run_stats(episode_rows, detail_rows, plan_rows)

    _write_csv(args.out / 'episodes.csv', episode_rows, EPISODE_FIELDS)
    _write_csv(args.out / 'episode_details.csv', detail_rows, DETAIL_FIELDS)
    _write_jsonl_gz(args.out / 'decisions.jsonl.gz', decision_rows)
    _write_jsonl_gz(args.out / 'trajectories.jsonl.gz', trajectory_rows)
    if plan_rows:
        _write_csv(args.out / 'plans.csv', plan_rows, PLAN_FIELDS)
    (args.out / 'summary.json').write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    (args.out / 'run_stats.json').write_text(
        json.dumps(stats, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

    config = {
        'run_id': run_id, 'agent': info['agent'], 'variant': info['variant'],
        'description': info['description'], 'rules': RULES,
        'agent_config': info['config'], 'split': args.split,
        'open': True, 'seed_first': args.seed_start, 'seed_last': seed_last,
        'episodes': args.seeds,
    }
    (args.out / 'config.json').write_text(
        json.dumps(config, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

    metadata = {
        'run_id': run_id, 'agent': info['agent'], 'variant': info['variant'],
        'description': info['description'], 'rules_commit': rules_commit,
        'source_commit': source_commit, 'dirty_tree': dirty_tree,
        'started_at': started_at, 'finished_at': finished_at,
        'duration_seconds': elapsed_seconds, 'environment': environment,
        'config': config, 'hyperparameters': info['config'],
        'validation': info['validation'],
        'evaluation': {**info['evaluation'], 'split': args.split,
                       'open': True, 'seed_first': args.seed_start,
                       'seed_last': seed_last, 'episodes': args.seeds,
                       'evaluation_rng': 17, 'exploration_enabled': False,
                       'learning_enabled': False},
        'command': command,
        'trace_coverage': 'all episodes; full raw trajectories; every mine decision including forced returns',
        'missing_fields': ('training logs and weights are null (deterministic planning solver); '
                           'expected_food_used, expected_water_used and expected_settlement_day '
                           'are null because the planner does not estimate them'),
        'notes': ('Balanced rules. Fixed-condition variants keep the common pack, '
                  'route, and no village purchases; the joint variant is a separate '
                  'free-purchase/route extension and is not a same-condition gain.'),
    }
    (args.out / 'run_metadata.json').write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
