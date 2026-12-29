"""Run either Bellman policy or compare both under the same scenarios."""

import argparse
import csv
import json
from pathlib import Path

from ai.evaluate import play, summarize

from . import VARIANTS, BellmanPolicy

CONFIRM_SEEDS = Path(__file__).with_name("confirm-seeds.csv")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=(*VARIANTS, "both"), default="both")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--seed", type=int)
    source.add_argument("--seeds", type=Path, help="CSV with a seed column")
    source.add_argument("--confirm", action="store_true", help="Use the 3,300 review scenarios")
    parser.add_argument("--limit", type=int, help="Use only the first N seeds from the CSV")
    parser.add_argument("--csv", type=Path, help="Save per-game results to a new CSV")
    args = parser.parse_args()

    if args.csv and args.csv.exists():
        parser.error(f"Output already exists: {args.csv}")
    if args.limit is not None and (args.limit < 1 or args.seed is not None):
        parser.error("--limit must be positive and used with --seeds or --confirm")
    if args.seed is not None:
        seeds = [args.seed]
    else:
        path = CONFIRM_SEEDS if args.confirm else args.seeds
        with path.open(newline="", encoding="utf-8-sig") as file:
            seeds = [int(row["seed"]) for row in csv.DictReader(file)]
        if not seeds or len(seeds) != len(set(seeds)):
            parser.error("Provide at least one seed with no duplicates.")
        seeds = seeds[:args.limit]

    names = tuple(VARIANTS) if args.model == "both" else (args.model,)
    metrics, rows = {}, []
    for name in names:
        policy = BellmanPolicy(name)
        games = [play(policy, seed, open=True, rules="balanced") for seed in seeds]
        rows.extend(dict(model=name, **game) for game in games)
        metrics[name] = games[0] if args.seed is not None else summarize(games)

    if args.csv:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        with args.csv.open("x", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
