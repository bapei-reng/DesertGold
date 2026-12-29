"""Paired evaluation on the real rules, without training or opening the Godot client."""

import argparse
import csv
import json
import sys
import time
from pathlib import Path
from statistics import mean

from .common import CashAgent, FixedAgent
from .env import DesertGoldEnv
from .splits import SPLITS


def play(agent, seed, open=True, *, observer=None, rules="classic"):
    env = DesertGoldEnv()
    agent.reset()
    state = env.reset(seed, open=open, rules=rules)
    elapsed = 0
    reached = False
    for step in range(1, 201):
        start = time.perf_counter_ns()
        action = agent.select_action(state)
        decision_ns = time.perf_counter_ns() - start
        elapsed += decision_ns
        before = state
        try:
            state, reward, done, info = env.step(action)
        except ValueError as error:
            raise ValueError(f"seed {seed}, step {step}: {error}") from error
        reached |= state["pos"] == 48 and state["end"] == ""
        if observer is not None:
            observer(step, before, action, state, reward, done, info, decision_ns)
        if done:
            settled = state["end"] == "已结算"
            return dict(seed=seed, open=open, score=state["score"], day=state["day"],
                        end=state["end"], reached_mine=reached, steps=step,
                        gold_returned=state["gold"] if settled else 0,
                        decision_ns=elapsed)
    raise RuntimeError(f"Too many actions for seed {seed}")


def summarize(rows):
    n = len(rows)
    arrived = [r for r in rows if r["reached_mine"]]
    steps = sum(r["steps"] for r in rows)
    return dict(episodes=n, mean_score=mean(r["score"] for r in rows), mine_count=len(arrived),
                mine_rate=len(arrived) / n,
                mean_score_given_mine=mean(r["score"] for r in arrived) if arrived else None,
                gold_rate=sum(r["gold_returned"] > 0 for r in rows) / n,
                empty_rate=sum(r["end"] == "已结算" and not r["gold_returned"] for r in rows) / n,
                death_rate=sum(r["end"] == "给养耗尽" for r in rows) / n,
                timeout_rate=sum(r["end"] == "超时未结算" for r in rows) / n,
                mean_decision_ms=sum(r["decision_ns"] for r in rows) / steps / 1e6)


def make_agent(name, model=None, *, rules="classic"):
    if rules == "balanced" and name in ("summit", "ranger", "voyager"):
        raise ValueError("This policy still uses the classic economy")
    if name == "trail":
        from .reinforcement.trail import Trail, DEFAULT
        return Trail(model or DEFAULT, rules=rules)
    if name == "summit":
        from .reinforcement.summit import Summit, DEFAULT
        return Summit(model or DEFAULT)
    if name == "ranger":
        from .reinforcement.ranger import Ranger
        return Ranger(model or Path("runs/tuning-1220/s-fast17/best.json"))
    if name == "voyager":
        from .reinforcement.voyager import Voyager
        return Voyager(model or Path("runs/tuning-1220/s-fast17/best.json"))
    if name == "a":
        from .reinforcement.agent import Agent
        return Agent(model)
    if name == "b":
        from .planning.agent import Agent
        return Agent()
    if name == "cash":
        return CashAgent()
    if name == "fixed":
        return FixedAgent()
    if name == "return":
        return FixedAgent(count=0)
    raise ValueError(f"Unknown agent: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent", choices=["fixed", "return", "cash", "a", "voyager", "ranger", "summit", "trail", "b"], default="fixed")
    parser.add_argument("--model", type=Path, help="Frozen weights for a, voyager, ranger, summit or trail")
    parser.add_argument("--split", choices=SPLITS, default="validation")
    parser.add_argument("--rules", choices=["classic", "balanced"], default="classic")
    parser.add_argument("--limit", type=int, help="first N seeds, default entire split")
    parser.add_argument("--hidden", action="store_true")
    parser.add_argument("--require-ready", action="store_true", help="reject an integration stub")
    parser.add_argument("--csv", type=Path, help="new output file; never overwrites")
    args = parser.parse_args()
    seeds = SPLITS[args.split]
    if args.limit is not None:
        if not 1 <= args.limit <= len(seeds):
            parser.error("limit must be within the split")
        seeds = seeds[:args.limit]
    if args.model and args.agent not in ("a", "voyager", "ranger", "summit", "trail"):
        parser.error("--model applies to --agent a, voyager, ranger, summit or trail")
    if args.agent in ("voyager", "ranger", "summit", "trail") and args.hidden:
        parser.error("This policy requires a public weather matrix")
    if args.rules == "balanced" and args.agent in ("summit", "ranger", "voyager"):
        parser.error("This policy still uses the classic economy")
    agent = make_agent(args.agent, args.model, rules=args.rules)
    if getattr(agent, "placeholder", False):
        if args.require_ready:
            parser.error("Install the completed agent before evaluation. The selected agent is a stub.")
        print("WARNING: integration stub using the fixed baseline. No model loaded.",
              file=sys.stderr)
    if args.csv and args.csv.exists():
        parser.error("CSV already exists; choose a new filename")
    label = args.agent + ("_stub" if getattr(agent, "placeholder", False) else "")
    started = time.perf_counter()
    rows = [dict(agent=label, split=args.split, rules=args.rules,
                 **play(agent, seed, not args.hidden, rules=args.rules))
            for seed in seeds]
    seconds = time.perf_counter() - started
    report = dict(agent=label, split=args.split, rules=args.rules, open=not args.hidden,
                  episodes_per_sec=len(rows) / seconds, **summarize(rows))
    if args.csv:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        with args.csv.open("x", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
