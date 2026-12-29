"""Replay and audit adaptive purchases and journeys on the shared validation split."""
import argparse
import csv
import gzip
from itertools import groupby
import json
from pathlib import Path

from ai.env import DesertGoldEnv
from ai.splits import SPLITS
from ai.tracking import _atomic_json, _timestamp
from .audit import audit_games, require
from .recording import conditions, digest, load, metadata, run_path, table
from .summit import Summit, SOURCE, level
from .traces import compact, export_games


def verify(folder, plans, games):
    trips = []
    env = DesertGoldEnv()
    with gzip.open(folder / "trajectories.jsonl.gz", "rt", encoding="utf-8") as stream:
        groups = groupby(map(json.loads, stream), key=lambda e: e["seed"])
        for game, plan, (seed, events) in zip(games, plans, groups, strict=True):
            s = env.reset(seed, open=True)
            positions, stops = [0], set()
            shop = dict(food=0, water=0)
            refills = 0
            pack = plan["pack"]
            retreat = plan.get("retreat", {})
            began = turned = False
            for e in events:
                if retreat and all(s[k] == v for k, v in retreat.items()):
                    turned = True
                a = e["action"]
                if a["action"] == "begin":
                    require(all(s[k] == v for k, v in pack.items()) and
                            s["money"] >= plan["budget"], f"Pack mismatch {seed}")
                    began = True
                if a["action"] == "buy" and s["day"]:
                    require(s["map"][s["pos"]] == "village", f"Not a village {seed}")
                    stops.add((s["day"], s["pos"]))
                    shop[a["item"]] += a["count"]
                s, reward, done, _ = env.step(a)
                require(compact(s) == e["after"] and reward == e["reward"] and done == e["done"],
                        f"Replay mismatch {seed}, step {e['step_index']}")
                if a["action"] == "move":
                    positions.append(s["pos"])
                refills += a["action"] == "refill"
            spent = 20 * shop["food"] + 50 * shop["water"]
            require(len(stops) <= 1 and spent <= plan["budget"], f"Village budget {seed}")
            distance = max(map(level, positions))
            require(seed == game["seed"] and began and distance > 0, f"No departure {seed}")
            if retreat:
                require(turned and level(retreat["pos"]) >= 7 and not game["reached_mine"],
                        f"Premature retreat {seed}")
            if s["end"] == "已结算":
                require(s["pos"] == 0 and (turned or game["reached_mine"]), f"Early settlement {seed}")
            trips.append(dict(seed=seed, **pack, budget=plan["budget"], village_spent=spent,
                              village_food=shop["food"], village_water=shop["water"],
                              stop=next(iter(stops), None), refills=refills, max_distance=distance,
                              moves=len(positions)-1, actual_positions=positions, retreat=turned,
                              retreat_state=retreat, reached_mine=game["reached_mine"],
                              end=game["end"], score=game["score"], gold_returned=game["gold_returned"]))
    with (folder / "voyages.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(trips[0]))
        writer.writeheader()
        writer.writerows(trips)
    return dict(departed=len(trips), min_distance=min(x["max_distance"] for x in trips),
                retreat=sum(x["retreat"] for x in trips),
                retreat_safe=sum(x["retreat"] and x["end"] == "已结算" for x in trips),
                village=sum(x["village_spent"] > 0 for x in trips),
                packs=len({tuple(p["pack"].values()) for p in plans}),
                tents=sum(x["tent"] for x in trips), replays=len(trips))


def evaluate(run, out, split="validation"):
    if split not in ("train", "validation"):
        raise ValueError("Use train or validation")
    seeds = SPLITS[split] if split == "validation" else SPLITS["train"][:100]
    meta = load(run / "manifest.json")
    for name, field in (("best.json", "frozen_model_sha256"), ("config.json", "config_sha256")):
        require(digest(run / name) == meta["artifacts"][field], f"Changed {name}")
    plans = []
    agent = Summit(run / "best.json", records=plans)
    out.mkdir(parents=True, exist_ok=False)
    marker = out / "INCOMPLETE"
    marker.touch()
    meta.update(run_id=out.parent.name + "-" + out.name, variant="summit",
                evaluation_source=metadata(), evaluation_started_at=_timestamp(),
                evaluation=conditions(split, seeds),
                extension=dict(**agent.options, budgets=agent.budgets, forecast_weight=agent.blend,
                               contribution_scope="raw Q before blending", mandatory_departure=True,
                               native_source_sha256=digest(SOURCE), compiler="g++ -std=c++17 -O3"))
    meta["evaluation"].update(pack="adaptive with compass, see voyages.csv",
        route_rule="finite horizon, minimum turn distance 7, up to one village purchase",
        decision_scope="equipment, supplies, travel, retreat, frozen Q and Bellman mining decision")
    meta["trace_coverage"] += " All actions, including village purchases and retreats."
    meta["artifacts"].update(frozen_model_path=run_path(run / "best.json"),
                             config_path=run_path(run / "config.json"), log_path=run_path(run / "updates.jsonl"))
    cmd = f'python -m ai.reinforcement.summit_report --run "{run_path(run)}" --split {split}'
    meta["commands"].update(evaluate=cmd + f' --out "{run_path(out)}"', replay=cmd + ' --out "<NEW_OUTPUT>"')
    games, _, comparison = export_games(out, agent, meta, seeds)
    table(out, "model_comparison.csv", [comparison])
    _, checks, _ = audit_games(out, meta)
    checks.update(verify(out, plans, games), status="passed")
    _atomic_json(out / "audit.json", checks)
    meta["evaluation_finished_at"] = _timestamp()
    meta["artifacts"]["outputs"] = sorted(p.name for p in out.iterdir() if p != marker)
    _atomic_json(out / "manifest.json", meta)
    marker.unlink()
    print(out.name, comparison["mean_score"], checks, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--split", choices=["train", "validation"], default="validation")
    evaluate(**vars(parser.parse_args()))
