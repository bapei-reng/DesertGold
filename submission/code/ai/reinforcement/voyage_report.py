"""Evaluate all-departure policies with a per-game movement and purchase audit."""
import argparse
import csv
import gzip
import json
from collections import Counter
from itertools import groupby
from pathlib import Path

from ai.env import UNITS
from ai.splits import SPLITS
from ai.tracking import _atomic_json, _timestamp
from .audit import audit_games, require
from .recording import conditions, digest, load, metadata, run_path, table
from .traces import export_games
from .voyager import Voyager
from .ranger import Ranger


def verify_trips(folder, plans, games, threshold, progress):
    trips = []
    with gzip.open(folder/"trajectories.jsonl.gz", "rt", encoding="utf-8") as stream:
        groups = groupby(map(json.loads, stream), key=lambda event: event["seed"])
        for game, plan, (seed, events) in zip(games, plans, groups, strict=True):
            bought = Counter()
            positions = [0]
            start = None
            refills = drifts = 0
            for e in events:
                action = e["action"]
                name = action["action"]
                if name == "buy":
                    bought[action["item"]] += action["count"]
                elif name == "begin":
                    start = e["after"]
                elif name == "move":
                    positions.append(e["after"]["pos"])
                    drifts += positions[-1] != action["target"]
                elif name == "refill":
                    refills += 1
            distance = max(i//7+i%7 for i in positions)
            require(seed == game["seed"] and start and distance > 0, f"No departure {seed}")
            cost = sum(UNITS[k]*bought[k] for k in UNITS)
            require(all(bought[k] == plan[k] == start[k] for k in UNITS)
                    and cost == start["load"] == 1000-start["money"], f"Wrong pack {seed}")
            retreat = plan.get("retreat")
            if retreat:
                _, day, pos, food, water, chance = retreat
                require(pos//7+pos%7 >= progress and chance < threshold and pos in positions,
                        f"Invalid retreat {seed}")
            if game["end"] == "已结算":
                require(positions[-1] == 0 and (retreat or game["reached_mine"]),
                        f"Premature settlement {seed}")
            trips.append(dict(seed=seed, **{k:bought[k] for k in UNITS}, cost=cost,
                              plan_out=plan["outward"], plan_back=plan["home"][::-1],
                              proxy_mines=plan["mines"], proxy_score=plan["estimate"],
                              max_distance=distance, moves=len(positions)-1, actual_positions=positions,
                              drifts=drifts, refills=refills, reached_mine=game["reached_mine"],
                              retreat=bool(retreat), retreat_day=day if retreat else None,
                              retreat_pos=pos if retreat else None, retreat_food=food if retreat else None,
                              retreat_water=water if retreat else None, survival_estimate=chance if retreat else None,
                              emergency_path=plan.get("escape"),
                              replans=json.dumps(plan.get("replans", [])),
                              end=game["end"], score=game["score"],
                              gold_returned=game["gold_returned"]))
    with (folder/"voyages.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(trips[0]))
        writer.writeheader()
        writer.writerows(trips)
    return dict(departed=len(trips), packs=len({tuple(x[k] for k in UNITS) for x in trips}),
                rerouted_games=sum(bool(p.get("replans")) for p in plans),
                min_distance=min(x["max_distance"] for x in trips),
                retreat=sum(x["retreat"] for x in trips),
                retreat_safe=sum(x["retreat"] and x["end"]=="已结算" for x in trips),
                no_compass=sum(1-x["compass"] for x in trips), tents=sum(x["tent"] for x in trips),
                detours=sum(len(x["plan_out"])+len(x["plan_back"])>26 for x in trips),
                gold_points=sum(x["score"] for x in trips if x["gold_returned"]),
                empty_points=sum(x["score"] for x in trips if x["end"]=="已结算" and not x["gold_returned"]))


def evaluate(run, out, threshold=None, progress=7, split="validation", ranger=False):
    if split not in ("train","validation"):
        raise ValueError("Only development and validation are supported")
    seeds = SPLITS[split] if split == "validation" else SPLITS["train"][:100]
    meta = load(run/"manifest.json")
    require(digest(run/"best.json") == meta["artifacts"]["frozen_model_sha256"]
            and digest(run/"config.json") == meta["artifacts"]["config_sha256"], "Model or configuration changed")
    plans = []
    if threshold is None:
        threshold = .25 if ranger else .10
    agent = (Ranger if ranger else Voyager)(run/"best.json", threshold=threshold,
                                           progress=progress, records=plans)
    out.mkdir(parents=True, exist_ok=False)
    marker = out/"INCOMPLETE"
    marker.touch()
    meta.update(run_id=out.parent.name+"-"+out.name, variant="voyager", evaluation_source=metadata(),
                evaluation_started_at=_timestamp(), evaluation=conditions(split,seeds),
                extension=dict(threshold=threshold, progress=progress, mandatory_departure=True))
    meta["evaluation"].update(pack="adaptive, see voyages.csv",
                               route_rule="outbound and inbound simple paths, supply and time constraints",
                               decision_scope="purchase, route, optional emergency return, frozen Q at mine")
    meta["trace_coverage"] += " Full evaluation, including purchases, diversions and retreats."
    meta["artifacts"].update(frozen_model_path=run_path(run/"best.json"),
                             config_path=run_path(run/"config.json"), log_path=run_path(run/"updates.jsonl"))
    cmd = (f'python -m ai.reinforcement.voyage_report --run "{run_path(run)}" '
           f'--split {split} --threshold {threshold} --progress {progress}')
    if ranger:
        cmd += ' --ranger'
        meta["variant"] = "ranger"
        meta["extension"].update(forecast_weight=agent.blend, reserve_cutoff=-8500,
                                 contribution_scope="raw Q before blending")
        meta["evaluation"].update(route_rule="adaptive reserve and weather-aware return paths",
            decision_scope="mandatory trip, emergency exit, frozen Q and Markov return forecast")
    meta["commands"].update(evaluate=cmd+f' --out "{run_path(out)}"', replay=cmd+' --out "<NEW_OUTPUT>"')
    rows, _, comparison = export_games(out, agent, meta, seeds)
    table(out, "model_comparison.csv", [comparison])
    _, checks, _ = audit_games(out, meta)
    checks.update(verify_trips(out, plans, rows, threshold, progress))
    checks["status"] = "passed"
    _atomic_json(out/"audit.json", checks)
    meta["evaluation_finished_at"] = _timestamp()
    meta["artifacts"]["outputs"] = sorted(p.name for p in out.iterdir() if p != marker)
    _atomic_json(out/"manifest.json", meta)
    marker.unlink()
    print(out.name, comparison["mean_score"], checks, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--threshold", type=float)
    parser.add_argument("--ranger", action="store_true", help="Use the reserve and weather-aware policy")
    parser.add_argument("--progress", type=int, default=7)
    parser.add_argument("--split", choices=["train","validation"], default="validation")
    evaluate(**vars(parser.parse_args()))
