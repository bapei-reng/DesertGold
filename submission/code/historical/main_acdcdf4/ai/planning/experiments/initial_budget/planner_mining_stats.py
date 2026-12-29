"""Replay planning experiments to record mining days, preserving per-game results."""
import csv
from pathlib import Path

from ai.planning.experiments.initial_budget.experiment_snapshot import NoSupplyAgent, UnlimitedLoadEnv

HERE = Path(__file__).resolve().parent
BASELINE = HERE / 'unlimited_supplies_budget_100seeds.csv'
SUMMARY = HERE / 'planner_score_mining_days.csv'
DETAIL = HERE / 'planner_score_mining_days_per_game.csv'


def play(budget, seed):
    env = UnlimitedLoadEnv()
    env.reset(seed, open=True)
    env._g['money'] = budget
    state = env.get_observation()
    agent = NoSupplyAgent(budget, samples=256, strategy='planner')
    agent.reset()
    reached, mines = False, 0
    for _ in range(200):
        action = agent.select_action(state)
        state, _, done, _ = env.step(action)
        mines += int(action['action'] == 'mine')
        reached |= state['pos'] == 48 and not done
        if done:
            return dict(budget=budget, seed=seed, score=state['score'],
                        reached_mine=int(reached), mining_days=mines,
                        end=state['end'], gold_returned=state['gold'] if state['end'] == '已结算' else 0)
    raise RuntimeError('game exceeded the action limit')


def write_new(path, rows):
    with path.open('x', encoding='utf-8', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def main():
    if SUMMARY.exists() or DETAIL.exists():
        raise FileExistsError('Output already exists. Move it before regenerating.')
    with BASELINE.open(encoding='utf-8', newline='') as file:
        baseline = {int(r['budget']): r for r in csv.DictReader(file) if r['strategy'] == 'planner'}
    summaries, details = [], []
    for budget in range(1000, 2001, 25):
        rows = [play(budget, seed) for seed in range(100)]
        reached = [r for r in rows if r['reached_mine']]
        total_score = sum(r['score'] for r in rows)
        if (abs(total_score / 100 - float(baseline[budget]['mean_score'])) > 1e-8 or
                len(reached) != int(baseline[budget]['reached_mine']) or
                sum(r['gold_returned'] > 0 for r in rows) != int(baseline[budget]['gold_settled']) or
                sum(r['end'] == '给养耗尽' for r in rows) != int(baseline[budget]['deaths'])):
            raise RuntimeError(f'Replay differs from recorded experiment at {budget}')
        summaries.append(dict(budget=budget, episodes=len(rows), mean_score=total_score / 100,
                              mean_mining_days=sum(r['mining_days'] for r in rows) / 100,
                              reached_mine=len(reached),
                              mean_mining_days_given_reached=(sum(r['mining_days'] for r in reached) / len(reached) if reached else '')))
        details.extend(rows)
    write_new(DETAIL, details)
    write_new(SUMMARY, summaries)
    print(f'Wrote {len(summaries)} summary rows and {len(details)} game rows. All scores and outcome counts match the original CSV.')


if __name__ == '__main__':
    main()
