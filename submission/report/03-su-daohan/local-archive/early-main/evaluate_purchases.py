"""Compare purchase plans on identical seeds using the same planning policy."""
import argparse
from statistics import mean
from baseline import run

PLANS = {
    'compass_food25_water22': [('compass', 1), ('food', 25), ('water', 22)],
    'compass_food30_water20': [('compass', 1), ('food', 30), ('water', 20)],
    'compass_food40_water18': [('compass', 1), ('food', 40), ('water', 18)],
    'compass_food45_water16': [('compass', 1), ('food', 45), ('water', 16)],
    'tent_food40_water8': [('tent', 1), ('food', 40), ('water', 8)],
}

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--count', type=int, default=20)
    parser.add_argument('--start', type=int, default=100)
    args = parser.parse_args()
    if args.count < 1:
        parser.error('--count must be positive')
    seeds = list(range(args.start, args.start + args.count))
    for name, purchases in PLANS.items():
        results = [run(seed, purchases, verbose=False) for seed in seeds]
        scores = [s['score'] for s in results]
        print(name, 'mean=', round(mean(scores), 1),
              'settled=', sum(s['end'] == '已结算' for s in results),
              'gold_settled=', sum(s['gold'] > 0 and s['end'] == '已结算' for s in results),
              'dead=', sum(s['end'] == '给养耗尽' for s in results),
              'scores=', scores, flush=True)
