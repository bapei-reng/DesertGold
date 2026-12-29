"""Read the exported files independently, including every compressed trace."""

import argparse
import csv
import gzip
import hashlib
import json
import math
from collections import Counter
from contextlib import ExitStack
from itertools import groupby
from pathlib import Path
from statistics import mean

from .recording import TEMPLATES, load


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        data = csv.DictReader(f)
        expected = (TEMPLATES / path.name).read_text(encoding="utf-8-sig").strip().split(",")
        require(data.fieldnames == expected, f"Header mismatch: {path}")
        yield from data


def audit_games(folder, meta):
    summary = load(folder / "summary.json")
    ev = meta["evaluation"]
    seeds = range(ev["seed_first"], ev["seed_last"] + 1)
    episodes = list(rows(folder / "episodes.csv"))
    details = list(rows(folder / "episode_details.csv"))
    require(len(episodes) == len(details) == ev["episodes"] == len(seeds), "Episode count mismatch")
    stats = Counter()
    scores = {}
    journeys = {}
    with ExitStack() as stack:
        def records(name):
            stream = stack.enter_context(gzip.open(folder / (name + ".jsonl.gz"), "rt", encoding="utf-8"))
            return map(json.loads, stream)

        events = records("trajectories")
        choices = records("decisions")
        is_a = meta["agent"] == "a"
        parts = rows(folder / "q_contributions.csv") if is_a else iter(())
        groups = groupby(parts, lambda row: (int(row["seed"]), int(row["step_index"])))
        for seed, game, extra in zip(seeds, episodes, details):
            for row in (game, extra):
                require((row["split"], row["open"], int(row["seed"])) ==
                        (ev["split"], str(ev["open"]), seed), f"Scenario mismatch {seed}")
            last = arrival = departure = None
            ns = mines = 0
            steps = int(game["steps"])
            journey = hashlib.sha256()
            for step in range(1, steps + 1):
                event = next(events, None)
                key = (seed, step)
                require(event and (event["seed"], event["step_index"]) == key, f"Trace gap {key}")
                before, last_after = event["before"], event["after"]
                if step == 1:
                    require(before["day"] == 0 and before["pos"] == 0, f"Start state {key}")
                else:
                    require(last == before, f"State discontinuity {key}")
                last = last_after
                require(event["done"] == (step == steps), f"Termination mismatch {key}")
                require(last["day"] - before["day"] == event["day_delta"], f"Clock mismatch {key}")
                ns += event["decision_ns"]
                action = event["action"]["action"]
                if arrival is None:
                    journey.update(json.dumps([before, event["action"], last, event["landing_weather"]],
                                              sort_keys=True).encode())
                mines += int(action == "mine")
                if last["pos"] == 48 and not event["done"] and arrival is None:
                    arrival = last["day"]
                if before["pos"] == 48:
                    d = next(choices, None)
                    require(d and (d["seed"], d["step_index"]) == key, f"Decision gap {key}")
                    require(d["choice"] == ("return" if action == "move" else action)
                            and d["choice"] in d["choices"], f"Action mismatch {key}")
                    if d["choice"] == "return" and departure is None:
                        departure = before["day"]
                    if is_a and not d["forced"]:
                        group, items = next(groups, (None, ()))
                        require(group == key, f"Missing contributions {key}")
                        items = list(items)
                        require({r["feature"] for r in items} == set(meta["training"]["features"]),
                                f"Missing features {key}")
                        delta = sum(float(r["contribution"]) for r in items)
                        q = {a:d["value_"+a] for a in ("mine","return")}
                        if meta["variant"] in ("ranger", "summit"):
                            diag = d["diagnostics"]
                            w = diag["forecast_weight"]
                            require(w == meta["extension"]["forecast_weight"], "Wrong forecast weight")
                            for a, v in q.items():
                                pred = diag["forecast"][a]
                                if meta["variant"] == "ranger":
                                    require(-1e-9 <= pred["survival"] <= 1+1e-9, "Invalid survival")
                                require(math.isclose(v, (1-w)*diag["raw_q"][a]+w*pred["score"],
                                                     abs_tol=1e-9), f"Forecast mismatch {key}")
                            require(d["choice"] == ("mine" if q["mine"] > q["return"] else "return"),
                                    f"Blended action mismatch {key}")
                            q = diag["raw_q"]
                        require(math.isclose(delta, q["mine"] - q["return"], abs_tol=1e-9),
                                f"Q difference mismatch {key}")
                        stats["feature_rows"] += len(items)
                    stats["decisions"] += 1
            require(ns == int(game["decision_ns"]), f"Timing mismatch {seed}")
            require(str(arrival is not None) == game["reached_mine"]
                    and extra["arrival_day"] == str(arrival or "")
                    and extra["return_day"] == str(departure or "")
                    and int(extra["mining_count"]) == mines, f"Episode details mismatch {seed}")
            settled = game["end"] == "已结算"
            expected = last["money"] + last["gold"] * last["price"] if settled else (
                -10000 if game["end"] == "给养耗尽" else 0)
            require(expected == int(game["score"]) == event["score"] == event["reward"]
                    and event["end"] == game["end"] and last["day"] == int(game["day"]),
                    f"Score mismatch {seed}")
            require(int(game["gold_returned"]) == (last["gold"] if settled else 0)
                    and extra["settlement_day"] == (game["day"] if settled else ""),
                    f"Settlement mismatch {seed}")
            scores[seed] = expected
            journeys[seed] = journey.digest()
            stats["actions"] += steps
            stats["reached"] += int(arrival is not None)
            stats[("gold" if last["gold"] else "empty") if settled else
                  ("death" if game["end"] == "给养耗尽" else "timeout")] += 1
        for source in (events, choices, groups):
            require(next(source, None) is None, "Extra rows after last scenario")
    require(stats["reached"] == summary["mine_count"] and summary["episodes"] == len(scores)
            and mean(scores.values()) == summary["mean_score"], "Summary mismatch")
    for kind in ("gold", "empty", "death", "timeout"):
        require(stats[kind] / len(scores) == summary[kind + "_rate"], f"Incorrect rate {kind}")
    return scores, dict(stats, episodes=len(scores)), journeys


def audit_training(run, meta):
    """Follow checkpointed intervals only. A crash can leave superseded log rows."""
    last = load(run / "latest.json")
    saved = last["state"]
    t = meta["training"]
    require(last["step"] == t["checkpoint_step"] == t["completed_updates"], "Checkpoint mismatch")
    curve = list(rows(run / "validation.csv"))
    best = max(curve, key=lambda r: float(r["mean_score"]))
    require(int(best["step"]) == meta["validation"]["chosen_step_or_candidate"]
            and float(best["mean_score"]) == meta["validation"]["mean_score"]
            and saved["best"] == load(run / "best.json"), "Selected model mismatch")
    require([int(r["step"]) for r in curve] == [r["step"] for r in saved["curve"]],
            "Validation history mismatch")
    intervals = list(rows(run / "rl_diagnostics.csv"))
    require(intervals, "No diagnostics recorded for this model")
    step = meta["sessions"][0]["from_step"]
    skipped = 0
    with (run / "updates.jsonl").open(encoding="utf-8") as logs:
        for interval in intervals:
            start, end = int(interval["step_start"]), int(interval["step_end"])
            require(step + 1 == start <= end, "Gap in training diagnostics")
            counts = Counter()
            error = 0
            for step in range(start, end + 1):
                for raw in logs:
                    try:
                        u = json.loads(raw)
                    except json.JSONDecodeError:
                        skipped += 1
                        continue
                    if u["session"] == interval["session"]:
                        break
                    skipped += 1
                else:
                    raise ValueError(f"Missing update {step}")
                require(u["step"] == step and u["target"] == last["target"]
                        and u["loss"] == 0.5 * u["td_error"] ** 2, f"Invalid update {step}")
                error += abs(u["td_error"])
                counts["forced_returns" if u["forced"] else u["action"] + "_choices"] += 1
                counts["exploratory_choices"] += int(u["exploratory"])
            require(all(int(interval[k]) == counts[k] for k in
                        ("mine_choices", "return_choices", "forced_returns", "exploratory_choices"))
                    and math.isclose(float(interval["mean_abs_td_error"]), error / (end - start + 1)),
                    f"Incorrect diagnostics through {end}")
            weights = load(run / interval["weights_file"])
            if end == int(best["step"]):
                require(weights == saved["best"]["model"], "Selected weights mismatch")
    require(step == last["step"] and weights == saved["model"], "Last weights mismatch")
    return dict(first_update=int(intervals[0]["step_start"]), last_update=step,
                checkpoint=last["step"], intervals=len(intervals), validation_points=len(curve),
                skipped_log_lines=skipped)


def audit(root):
    a, stats, journeys = audit_games(root, load(root / "manifest.json"))
    b, fixed, controls = audit_games(root / "fixed", load(root / "fixed/manifest.json"))
    require(journeys == controls, "Actions or observations differ before the first mine decision")
    pairs = list(rows(root / "paired.csv"))
    require(a.keys() == b.keys() and len(pairs) == len(a), "Unpaired games")
    for seed, row in zip(a, pairs):
        require(seed == int(row["seed"]) and a[seed] - b[seed] == int(row["delta"]),
                f"Pair mismatch {seed}")
    p = load(root / "paired_summary.json")
    require(p["pairs"] == len(pairs) and p["mean_a_minus_b"] == mean(int(r["delta"]) for r in pairs)
            and p["a_wins"] == sum(a[k] > b[k] for k in a)
            and p["b_wins"] == sum(a[k] < b[k] for k in a)
            and p["ties"] == sum(a[k] == b[k] for k in a), "Paired summary mismatch")
    return dict(status="passed", agent_a=stats, fixed=fixed, paired_games=len(pairs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    print(json.dumps(audit(parser.parse_args().report), indent=2))
