"""Compare CSV runs only when they contain the same scenario keys."""

import argparse
import csv
import json
from statistics import mean


def read(path):
    scores = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = row["split"], row["open"], int(row["seed"])
            if key in scores:
                raise ValueError(f"Duplicate scenario: {key}")
            scores[key] = int(row["score"])
    if not scores:
        raise ValueError("Empty CSV")
    return scores


def compare(a, b):
    if a.keys() != b.keys():
        raise ValueError("The two runs must have identical splits, seeds and weather visibility")
    delta = [a[k] - b[k] for k in a]
    return dict(pairs=len(delta), mean_a_minus_b=mean(delta),
                a_wins=sum(x > 0 for x in delta), ties=delta.count(0),
                b_wins=sum(x < 0 for x in delta))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("a")
    parser.add_argument("b")
    args = parser.parse_args()
    print(json.dumps(compare(read(args.a), read(args.b)), indent=2))
