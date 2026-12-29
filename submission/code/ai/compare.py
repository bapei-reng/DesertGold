"""Compare CSV runs only when they contain the same scenario keys."""

import argparse
import csv
import json
from statistics import mean

from .evaluate import summarize


def read_rows(path):
    rows = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            rules = row.get("rules", "classic")
            if rules not in ("classic", "balanced"):
                raise ValueError(f"Invalid rule set in {path}: {rules!r}")
            if row.get("agent", "").endswith("_stub"):
                raise ValueError(f"Evaluation contains an integration stub: {path}")
            key = rules, row["split"], row["open"], int(row["seed"])
            if key in rows:
                raise ValueError(f"Duplicate scenario: {key}")
            rows[key] = row
    if not rows:
        raise ValueError("Empty CSV")
    if len({key[:3] for key in rows}) != 1:
        raise ValueError(f"Expected one rule set, split and weather visibility in {path}")
    return rows


def read(path):
    return {key: int(row["score"]) for key, row in read_rows(path).items()}


def compare(a, b):
    if a.keys() != b.keys():
        raise ValueError("The two runs must have identical rules, splits, seeds and weather visibility")
    delta = [a[k] - b[k] for k in a]
    return dict(pairs=len(delta), mean_a_minus_b=mean(delta),
                a_wins=sum(x > 0 for x in delta), ties=delta.count(0),
                b_wins=sum(x < 0 for x in delta))


def metrics(rows):
    parsed = [dict(score=int(r["score"]), reached_mine=r["reached_mine"] == "True",
                   gold_returned=int(r["gold_returned"]), end=r["end"],
                   steps=int(r["steps"]), decision_ns=int(r["decision_ns"]))
              for r in rows.values()]
    return summarize(parsed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("a")
    parser.add_argument("b")
    parser.add_argument("--metrics", action="store_true", help="include each agent's outcome rates")
    args = parser.parse_args()
    a, b = read_rows(args.a), read_rows(args.b)
    result = compare({key: int(row["score"]) for key, row in a.items()},
                     {key: int(row["score"]) for key, row in b.items()})
    if args.metrics:
        rules, split, open_weather, _ = next(iter(a))
        result.update(rules=rules, split=split, open=open_weather == "True", a=metrics(a), b=metrics(b))
    print(json.dumps(result, indent=2))
