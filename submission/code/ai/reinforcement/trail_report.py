"""Export and independently verify an all-stage Trail evaluation."""
import argparse
from collections import Counter
import csv
import gzip
from itertools import groupby
import json
import math
from pathlib import Path

from ai.env import DesertGoldEnv
from ai.splits import SPLITS, CONFIG
from ai.tracking import _atomic_json, _timestamp
from .audit import audit_games, require
from .recording import TEMPLATES, conditions, digest, load, metadata, run_path, table
from .traces import compact, export_games
from .trail import Trail, FEATURES, distance


def check_training(run, cfg):
    latest = load(run / "latest.json")
    first = load(run / "first.json")
    require(first["step"] == 1 and latest["step"] == cfg["updates"], "Checkpoint gap")
    counts = Counter()
    with (run / "updates.jsonl").open(encoding="utf-8") as stream:
        for i, line in enumerate(stream, 1):
            u = json.loads(line)
            require(u["step"] == i and u["target"] == cfg["updates"], "Non-contiguous log")
            require(math.isclose(u["loss"], .5*u["td"]**2) and
                    math.isclose(u["reward"] + u["max_next"] - u["q"], u["td"], abs_tol=1e-10),
                    "TD mismatch")
            counts[u["stage"]] += 1
    require(sum(counts.values()) == latest["step"], "Training log incomplete")
    return counts


def verify(out, model, games):
    env = DesertGoldEnv()
    weights = list(model.state_dict().values())
    journeys, counts = [], Counter()
    with gzip.open(out/"trajectories.jsonl.gz", "rt", encoding="utf-8") as events, \
         gzip.open(out/"stages.jsonl.gz", "rt", encoding="utf-8") as choices:
        streams = [groupby(map(json.loads, f), key=lambda e: e["seed"]) for f in (events, choices)]
        for game, (seed, steps), (s2, decisions) in zip(games, *streams, strict=True):
            require(seed == s2 == game["seed"], "Order mismatch")
            rows = {row["step_index"]: row for row in decisions}
            s = env.reset(seed, open=True)
            positions = [0]
            pack, village = Counter(), Counter()
            turn = 0
            refills = cost = 0
            for e in steps:
                a = e["action"]
                r = rows.pop(e["step_index"], None)
                if r:
                    counts[r["stage"]] += 1
                    q = sum(w*x for w, x in zip(weights, r["x"], strict=True))
                    require(not r["explore"] and math.isclose(q, r["q"], abs_tol=1e-9)
                            and q >= r["best"] - 1e-9, "Q mismatch")
                    opt = r["option"]
                    if r["stage"] == "pack":
                        planned = dict(food=opt["food"], water=opt["water"], tent=opt["tent"], compass=1)
                    if not turn and s["day"] and s["pos"] != 48 and not game["reached_mine"] and (
                            opt["goal"] == distance(s["pos"])):
                        turn = distance(s["pos"])
                        require(turn >= 7, "Early turn")
                    if r["stage"] == "mine":
                        require((opt["target"] == 48) == (a["action"] == "mine"), "Wrong mine action")
                if a["action"] == "buy":
                    if s["day"]:
                        village[a["item"]] += a["count"]
                        cost += (20 if a["item"] == "food" else 50)*a["count"]
                    else:
                        pack[a["item"]] += a["count"]
                if a["action"] == "begin":
                    require(all(pack[k] == planned[k] for k in planned), "Purchase mismatch")
                refills += a["action"] == "refill"
                s, raw, done, _ = env.step(a)
                if a["action"] == "move":
                    positions.append(s["pos"])
                require(compact(s) == e["after"] and raw == e["reward"] and done == e["done"],
                        f"Replay mismatch {seed}")
            far = max(map(distance, positions))
            require(not rows and far > 0, "Missing departure or skipped decision")
            require(game["end"] != "已结算" or turn or game["reached_mine"], "Early settlement")
            journeys.append(dict(seed=seed, **planned, village_food=village["food"],
                village_water=village["water"], village_spent=cost, refills=refills,
                max_distance=far, retreat_distance=turn, positions=positions,
                reached_mine=game["reached_mine"], gold_returned=game["gold_returned"],
                end=game["end"], score=game["score"]))
    with (out/"voyages.csv").open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(journeys[0]))
        writer.writeheader()
        writer.writerows(journeys)
    return dict(departed=len(journeys), stages=counts, replays=len(journeys),
                packs=len({(r["food"],r["water"],r["tent"]) for r in journeys}),
                village=sum(r["village_spent"] > 0 for r in journeys),
                retreats=sum(r["retreat_distance"] > 0 for r in journeys),
                min_distance=min(r["max_distance"] for r in journeys))


def evaluate(run, out, split="validation"):
    seeds = SPLITS["validation"] if split == "validation" else range(3000,4000)
    if split not in ("train","validation"):
        raise ValueError("Use development or validation only")
    cfg = load(run/"config.json")
    best = load(run/"best.json")
    require(best == load(run/"latest.json")["state"]["best"] and best["config"] == cfg,
            "Mismatched model or configuration")
    updates = check_training(run, cfg)
    model = Trail(run/"best.json")
    out.mkdir(parents=True, exist_ok=False)
    marker = out/"INCOMPLETE"
    marker.touch()
    meta = load(TEMPLATES/"manifest.json")
    meta.update(metadata(), run_id=out.parent.name+"-"+out.name, agent="a", variant="trail",
                split_version=CONFIG["version"], model_version="linear-travel-q",
                started_at=_timestamp(), evaluation=conditions(split,seeds),
                trace_coverage="All actions, all stage choices, raw Q contrasts at the mine")
    meta["environment"]["dependencies"] = "Python standard library and g++ (C++17)"
    meta["training"].update(training_rng=cfg["seed"], seed_first=100000, seed_last=999999,
        features=FEATURES, loss_definition="0.5 TD error squared", reward_scale=.0001,
        target_updates=cfg["updates"], completed_updates=sum(updates.values()),
        checkpoint_step=cfg["updates"], hyperparameters=cfg)
    meta["validation"].update(seed_first=50000, seed_last=49999+cfg["games"],
        selection_rule="development mean minus 18000 times death rate above .04",
        chosen_step_or_candidate=best["metrics"]["step"], mean_score=best["metrics"]["mean_score"])
    meta["evaluation"].update(pack="Q-selected with compass", route_rule="Q-selected monotone corridors",
                             decision_scope="pack, travel, turn, trade, mining, return")
    meta["artifacts"].update(frozen_model_path=run_path(run/"best.json"),
        frozen_model_sha256=digest(run/"best.json"), config_sha256=digest(run/"config.json"),
        config_path=run_path(run/"config.json"), log_path=run_path(run/"updates.jsonl"))
    meta["commands"].update(evaluate=f"python -m ai.reinforcement.trail_report --run {run_path(run)} "
                                      f"--split {split} --out {run_path(out)}")
    games, _, comparison = export_games(out, model, meta, seeds)
    table(out, "model_comparison.csv", [comparison])
    _, checks, _ = audit_games(out, meta)
    checks.update(verify(out, model, games), status="passed", training_updates=updates)
    _atomic_json(out/"audit.json", checks)
    meta["finished_at"] = _timestamp()
    meta["artifacts"]["outputs"] = sorted(p.name for p in out.iterdir() if p != marker)
    _atomic_json(out/"manifest.json", meta)
    marker.unlink()
    print(out, comparison["mean_score"], checks, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--split", choices=("train","validation"), default="validation")
    evaluate(**vars(p.parse_args()))
