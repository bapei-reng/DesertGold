"""Record original actions, not MineTask's composite return transition."""
import gzip
import json
import math
import time
from contextlib import ExitStack
from statistics import mean, stdev

from ai.common import MINE, RETURN, FixedAgent, options
from ai.evaluate import play, summarize
from ai.tracking import _atomic_json
from .features import extract
from .recording import TEMPLATES, load, table, writer


OBS = tuple(load(TEMPLATES / "trajectory_record.json")["before"])


def line(stream, data):
    stream.write(json.dumps(data, ensure_ascii=False, allow_nan=False,
                            separators=(",", ":")) + "\n")


def compact(state):
    return {k: state[k] for k in OBS}


def contribution_rows(model, state, key):
    x = {a: extract(state, a, model.group) for a in (MINE, RETURN)}
    for f in x[MINE]:
        wm, wr = (model.weights[a].get(f, 0.0) for a in (MINE, RETURN))
        xm, xr = x[MINE][f], x[RETURN][f]
        yield dict(key, feature=f, x_mine=xm, w_mine=wm, x_return=xr, w_return=wr,
                   contribution=wm * xm - wr * xr)


class Trace:
    """Observer called after env.step and outside the per-action timer."""

    def __init__(self, folder, agent, meta, stack):
        self.agent = agent
        self.meta = meta
        self.paths = {}
        for name in ("trajectories", "decisions"):
            self.paths[name] = stack.enter_context(gzip.open(
                folder / (name + ".jsonl.gz"), "wt", encoding="utf-8", compresslevel=3))
        self.contributions = None
        self.stages = None
        if meta["variant"] == "trail":
            self.stages = stack.enter_context(gzip.open(
                folder / "stages.jsonl.gz", "wt", encoding="utf-8", compresslevel=3))
        if meta["agent"] == "a":
            name = "q_contributions.csv"
            f = stack.enter_context((folder / name).open("x", encoding="utf-8-sig", newline=""))
            self.contributions = writer(f, name)

    def start(self, seed):
        ev = self.meta["evaluation"]
        self.key = dict(run_id=self.meta["run_id"], split=ev["split"], open=ev["open"], seed=seed)
        self.decisions = []
        self.arrival = self.departure = None
        self.count = self.step = 0

    def __call__(self, step, before, action, after, reward, done, info, decision_ns):
        self.step = step
        key = dict(self.key, step_index=step)
        if self.stages is not None and self.agent.decision:
            line(self.stages, dict(key, day=before["day"], pos=before["pos"], **self.agent.decision))
        a = action["action"]
        landing = after["history"][-1]["weather"] if a in ("move", "stay", "mine") else None
        line(self.paths["trajectories"], dict(key, before=compact(before), after=compact(after),
             action=action, legal=before["legal"], landing_weather=landing, reward=reward,
             done=done, decision_ns=decision_ns, **info))
        if after["pos"] == 48 and not done and self.arrival is None:
            self.arrival = after["day"]
        self.count += int(a == "mine")
        if before["pos"] == 48:
            choice = MINE if a == "mine" else RETURN
            if choice == RETURN and self.departure is None:
                self.departure = before["day"]
            self.record_decision(key, before, choice)
        if done:
            failed = info["end"] == "给养耗尽"
            resource = None
            if failed:
                resource = ("both" if not after["water"] and not after["food"] else
                            "water" if not after["water"] else "food")
            self.detail = dict(self.key, arrival_day=self.arrival, mining_count=self.count,
                               return_day=self.departure, settlement_day=after["day"]
                               if info["end"] == "已结算" else None, remaining_food=after["food"],
                               remaining_water=after["water"], remaining_money=after["money"],
                               gold_held=after["gold"], failure_pos=after["pos"] if failed else None,
                               failure_resource=resource)

    def record_decision(self, key, s, choice):
        allowed = options(s)
        forced = len(allowed) == 1
        scores = {}
        unit = None
        diagnostics = {}
        if self.stages is not None:
            policy = self.agent.decision
            unit = "training reward (shaped, raw score / 10000)"
            scores[choice] = policy["q"]
            diagnostics = dict(model_step=self.meta["validation"]["chosen_step_or_candidate"],
                               feature_group="trail", epsilon=0, exploratory=False)
            if not forced:
                other = RETURN if choice == MINE else MINE
                scores[other] = policy["alternative"]
                if scores[other] is None or scores[choice] < scores[other]:
                    raise ValueError("Missing or better alternative at mine")
                x = {choice: policy["x"], other: policy["alternative_x"]}
                for (name, w), xm, xr in zip(self.agent.state_dict().items(), x[MINE], x[RETURN], strict=True):
                    self.contributions.writerow(dict(key, feature=name, x_mine=xm, w_mine=w,
                        x_return=xr, w_return=w, contribution=w * (xm - xr)))
                diagnostics["contributions_file"] = "q_contributions.csv"
        elif self.contributions is not None:
            diagnostics = dict(feature_group=self.agent.model.group,
                               model_step=self.meta["validation"]["chosen_step_or_candidate"],
                               epsilon=0, exploratory=False, tie_break=None, contributions_file=None)
            if not forced:
                scores = self.agent.last_scores
                unit = "game_score/10000"
                if self.meta.get("extension") and self.meta["variant"] != "summit":
                    s = dict(s, planned_route=self.agent.path)
                rows = list(contribution_rows(self.agent.model, s, key))
                raw = scores
                if self.meta["variant"] == "summit":
                    raw = self.agent.raw_q
                    unit = "blended utility / 10000"
                    diagnostics.update(raw_q=raw, forecast_weight=self.agent.blend,
                        forecast={a: dict(score=v) for a, v in self.agent.forecast.items()},
                        reserve=self.agent.reserve, detours=self.agent.k)
                if self.meta["variant"] == "ranger":
                    raw = self.agent.raw_q
                    diagnostics.update(raw_q=raw, forecast_weight=self.agent.blend,
                        forecast={a:dict(score=v, survival=p)
                                  for a,(v,p) in self.agent.lookahead.items()})
                if not math.isclose(sum(r["contribution"] for r in rows),
                                    raw[MINE] - raw[RETURN], abs_tol=1e-9):
                    raise ValueError("Feature contributions do not match action values")
                if choice != max(scores, key=scores.get):
                    raise ValueError("Recorded choice differs from frozen policy")
                self.contributions.writerows(rows)
                diagnostics.update(contributions_file="q_contributions.csv",
                                   tie_break=RETURN if scores[MINE] == scores[RETURN] else None)
        else:
            diagnostics["fixed_mining_count"] = self.agent.count
        record = dict(key, **{k: s[k] for k in ("day", "pos", "food", "water", "gold", "weather")},
                      choices=allowed, choice=choice, forced=forced, value_mine=scores.get(MINE),
                      value_return=scores.get(RETURN), value_unit=unit, diagnostics=diagnostics)
        line(self.paths["decisions"], record)
        self.decisions.append(record)


def export_games(folder, agent, meta, seeds):
    rows, details, decisions = [], [], {}
    ev = meta["evaluation"]
    started = time.perf_counter()
    with ExitStack() as stack:
        observer = Trace(folder, agent, meta, stack)
        for seed in seeds:
            observer.start(seed)
            try:
                result = play(agent, seed, ev["open"], observer=observer)
            except Exception as exc:
                _atomic_json(folder / "error.json", dict(seed=seed, last_step=observer.step,
                             run_id=meta["run_id"], error=str(exc)))
                raise
            rows.append(dict(agent=meta["agent"], split=ev["split"], **result))
            details.append(observer.detail)
            decisions[seed] = observer.decisions
    seconds = time.perf_counter() - started
    report = dict(agent=meta["agent"], split=ev["split"], open=ev["open"],
                  episodes_per_sec=len(rows) / seconds, **summarize(rows))
    table(folder, "episodes.csv", rows)
    table(folder, "episode_details.csv", details)
    _atomic_json(folder / "summary.json", report)
    return rows, decisions, comparison_row(meta, report, rows, details)


def comparison_row(meta, report, rows, details):
    settlements = [r for r in rows if r["end"] == "已结算"]
    returned = [d["return_day"] for d in details if d["return_day"] is not None]
    result = {k: v for k, v in report.items() if k != "episodes_per_sec"}
    return dict(result, run_id=meta["run_id"], variant=meta["variant"],
                training_rng=meta["training"]["training_rng"], seed_first=rows[0]["seed"],
                seed_last=rows[-1]["seed"], score_sd=stdev(r["score"] for r in rows)
                if len(rows) > 1 else None, settled_count=len(settlements),
                mean_score_given_settlement=mean(r["score"] for r in settlements) if settlements else None,
                mean_mining_count=mean(d["mining_count"] for d in details),
                mean_gold_returned=mean(r["gold_returned"] for r in rows),
                return_count=len(returned), mean_return_day=mean(returned) if returned else None,
                mean_settlement_day=mean(r["day"] for r in settlements) if settlements else None)


def training_samples(folder, samples):
    """Replay recorded training choices, not the final policy, without advancing any RNG."""
    path = folder / "training_samples.jsonl.gz"
    with gzip.open(path, "wt", encoding="utf-8", compresslevel=3) as stream:
        for sample in samples:
            actions = []
            def capture(step, before, action, after, reward, done, info, decision_ns):
                actions.append(dict(step_index=step, action=action, before=compact(before),
                                    after=compact(after), reward=reward, **info))
            policy = FixedAgent(sample["choices"].count(MINE))
            row = play(policy, sample["seed"], sample["open"], observer=capture)
            choices = [MINE if r["action"]["action"] == "mine" else RETURN
                       for r in actions if r["before"]["pos"] == 48]
            if choices != sample["choices"] or row["score"] != sample["score"]:
                raise ValueError("Training replay action or score mismatch")
            line(stream, dict(sample, actions=actions))
