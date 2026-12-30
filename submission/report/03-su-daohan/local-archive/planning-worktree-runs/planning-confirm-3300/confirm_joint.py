"""Run JointAgent on the 3,300 review scenarios shared by the group."""
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from ai.evaluate import play, summarize
from ai.planning.joint_agent import JointAgent

SEEDS = ROOT / "ai" / "bellman_planning" / "confirm-seeds.csv"
OUT = Path(__file__).resolve().parent


def config_tag():
    return "b-joint-free-v1: samples=64, pre=8, top=32, max_mines=6, seed=17, zf=2, zw=2, tents=0/1"


def main():
    with SEEDS.open(newline="", encoding="utf-8-sig") as f:
        seeds = [int(row["seed"]) for row in csv.DictReader(f)]
    assert len(seeds) == 3300 and len(set(seeds)) == 3300
    rows = []
    started = time.perf_counter()
    for i, seed in enumerate(seeds, 1):
        agent = JointAgent(samples=64, max_mines=6, seed=17,
                           pre_samples=8, top=32, zf=2.0, zw=2.0,
                           tents=(0, 1))
        game = play(agent, seed, open=True, rules="balanced")
        game["agent"] = "joint"
        rows.append(game)
        if i % 100 == 0:
            print(f"{i}/{len(seeds)} elapsed={time.perf_counter()-started:.1f}s", flush=True)
    out_csv = OUT / "joint-3300.csv"
    fields = ["agent", "seed", "open", "score", "day", "end", "reached_mine",
              "steps", "gold_returned", "decision_ns"]
    with out_csv.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows({k: row[k] for k in fields} for row in rows)
    summary = summarize(rows)
    summary.update({
        "config": config_tag(),
        "seeds": str(SEEDS),
        "n_seeds": len(seeds),
        "mean_planning_ms": sum(r["decision_ns"] for r in rows) / len(rows) / 1e6,
        "wall_seconds": time.perf_counter() - started,
    })
    (OUT / "joint-3300-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
