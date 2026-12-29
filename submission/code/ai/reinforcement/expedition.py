"""Optional separate experiment: equal-length route selection and a departure rule."""
from functools import lru_cache
from ai.common import route
from ai.env import NEAR, price
from .agent import Agent
from .supply import enough, weather_rates


def shortest_paths(path=(0,)):
    # From (0,0) to (6,6), 12 moves is the Manhattan lower bound.
    # All monotone paths traverse the two mandatory passes.
    if path[-1] == 48:
        yield path
        return
    for target in NEAR[path[-1]]:
        if target > path[-1]:
            yield from shortest_paths(path + (target,))


PATHS = tuple(sorted(shortest_paths()))


def estimate(path, terrain, hot, storm, mines):
    """Screen trips by approximate expected payoff. Actual mining stays with Q."""
    # Each mine uses twice a normal move's supplies. Treat the two charges
    # as independent here only, and enforce survival *before* refilling.
    travel = path[1:] + (48,)*(2*mines) + path[-2::-1]
    days = 1 + sum(1 + (terrain[i] == "pass") for i in path[1:] + path[-2::-1]) + mines
    if days > 35:
        return -10000.
    chance = enough(len(travel), 39-len(travel), storm)
    water, start = 20, 0
    for j, pos in enumerate(travel, 1):
        if terrain[pos] == "oasis" or pos == 0:
            length = j-start
            chance *= enough(length, (water-length-1)//2, hot)
            start = j
            food = max(0, round(40-j*(1+storm)))
            gold = 50*mines if j > 12 else 0
            water = min(25, (900-10*food-gold)//25)
    return chance*(10000+50*mines*price(days))-10000


@lru_cache(maxsize=4096)
def plan(terrain, matrix, reroute):
    hot, storm = weather_rates(matrix)
    routes = PATHS if reroute else (route(terrain),)
    # Paths with identical refill indices have the same proxy under this model.
    options = {}
    for path in routes:
        indices = tuple(i for i, pos in enumerate(path) if terrain[pos] == "oasis")
        options.setdefault(indices, path)
    candidates = ((estimate(path, terrain, hot, storm, n), path, n)
                  for path in options.values() for n in range(1, 5))
    return max(candidates, key=lambda t: t[0])


class Expedition(Agent):
    """Same pack. Declining a trip after purchase earns zero, counted as empty."""
    def __init__(self, model, *, reroute=True, gate=True, departures=None):
        super().__init__(model)
        self.reroute, self.gate = reroute, gate
        self.departures = departures

    def reset(self):
        super().reset()
        self.path = None
        self.declined = False

    def select_action(self, state):
        if state["day"] == 0:
            return super().select_action(state)
        if self.path is None:
            self.estimate, self.path, self.proxy_mines = plan(
                tuple(state["map"]), tuple(map(tuple, state["matrix"])), self.reroute)
            self.declined = self.gate and self.estimate <= 0
            if self.departures is not None:
                self.departures.append(dict(declined=self.declined, estimate=self.estimate,
                                            proxy_mines=self.proxy_mines, path=self.path))
            if self.declined:
                return dict(action="settle")
        if "refill" in state["legal"]["actions"] or (self.returning and state["pos"] == 0):
            return super().select_action(state)
        if state["pos"] == 48:
            if "mine" in state["legal"]["actions"]:
                choice = self.choose_at_mine(dict(state, planned_route=self.path))
                if choice == "mine":
                    return dict(action="mine")
            self.returning = True
        i = self.path.index(state["pos"])
        return dict(action="move", target=self.path[i + (-1 if self.returning else 1)])


def evaluate(run, out, *, reroute, gate, split="validation"):
    """Single-arm evaluation. Never use controlled pairing on different itineraries."""
    import csv
    from pathlib import Path
    from ai.splits import SPLITS
    from ai.tracking import _atomic_json, _timestamp
    from .audit import audit_games
    from .recording import conditions, load, digest, metadata, run_path, table
    from .traces import export_games

    run, out = Path(run), Path(out)
    if split not in ("validation", "train"):
        raise ValueError("This experiment is only for development and validation")
    seeds = SPLITS[split] if split == "validation" else SPLITS["train"][:100]
    meta = load(run/"manifest.json")
    if digest(run/"best.json") != meta["artifacts"]["frozen_model_sha256"]:
        raise ValueError("Frozen weights changed")
    if meta["variant"] != "supply":
        raise ValueError("Use the supply model")
    model = Expedition(run/"best.json", reroute=reroute, gate=gate, departures=[])
    out.mkdir(parents=True, exist_ok=False)
    incomplete = out/"INCOMPLETE"
    incomplete.touch()
    meta.update(run_id=out.parent.name+"-"+out.name, evaluation=conditions(split, seeds),
                evaluation_source=metadata(), evaluation_started_at=_timestamp(),
                variant="supply-extension", extension=dict(reroute=reroute, gate=gate))
    ev = meta["evaluation"]
    if reroute:
        ev["route_rule"] = "max estimated round-trip value over shortest monotone routes, reverse return"
    if gate:
        ev["decision_scope"] = "decline if estimated value <= 0 after same pack, else mine or return"
    meta["trace_coverage"] += " Full evaluation including trips declined at camp."
    meta["artifacts"].update(frozen_model_path=run_path(run/"best.json"),
                             config_path=run_path(run/"config.json"), log_path=run_path(run/"updates.jsonl"))
    cmd = (f'python -m ai.reinforcement.expedition --run "{run_path(run)}" --split {split}' +
           (" --reroute" if reroute else "") + (" --gate" if gate else ""))
    meta["commands"].update(evaluate=cmd + f' --out "{run_path(out)}"', replay=cmd+' --out "<NEW_OUTPUT>"')
    rows, _, comparison = export_games(out, model, meta, seeds)
    table(out, "model_comparison.csv", [comparison])
    with (out/"departures.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["seed","declined","estimate","proxy_mines","path","end","score"])
        writer.writeheader()
        for decision, game in zip(model.departures, rows, strict=True):
            if decision["declined"] and (game["score"] != 0 or game["reached_mine"] or game["end"] != "已结算"):
                raise ValueError("Bad settlement on a declined trip")
            writer.writerow(dict(decision, seed=game["seed"], end=game["end"], score=game["score"]))
    _, checks, _ = audit_games(out, meta)
    declined = sum(d["declined"] for d in model.departures)
    checks.update(status="passed", declined=declined, departed=len(rows)-declined)
    _atomic_json(out/"audit.json", checks)
    meta["evaluation_finished_at"] = _timestamp()
    meta["artifacts"]["outputs"] = sorted(p.name for p in out.iterdir() if p != incomplete)
    _atomic_json(out/"manifest.json", meta)
    incomplete.unlink()
    print(out.name, checks, comparison["mean_score"], flush=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--split", choices=["train", "validation"], default="validation")
    parser.add_argument("--reroute", action="store_true")
    parser.add_argument("--gate", action="store_true")
    args = parser.parse_args()
    evaluate(**vars(args))
