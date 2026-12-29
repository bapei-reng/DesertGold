"""Versioned run metadata and resume-safe training diagnostics for A."""

import csv
import hashlib
import json
import platform
import subprocess
import time
from dataclasses import asdict
from pathlib import Path

from ai.common import MINE, RETURN, PACK
from ai.splits import SPLITS
from ai.tracking import _atomic_json, _timestamp

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "results" / "templates"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def writer(file, name):
    with (TEMPLATES / name).open(encoding="utf-8-sig") as f:
        fields = next(csv.reader(f))
    result = csv.DictWriter(file, fieldnames=fields)
    result.writeheader()
    return result


def table(folder, name, rows):
    temp = folder / (name + ".tmp")
    with temp.open("w", encoding="utf-8-sig", newline="") as f:
        writer(f, name).writerows(rows)
    temp.replace(folder / name)


def git(*args):
    try:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True,
                                       stderr=subprocess.DEVNULL, timeout=5).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def metadata():
    dirty = git("status", "--porcelain", "--", "ai", "game.gd", "results/templates")
    return dict(source_commit=git("rev-parse", "HEAD"),
                rules_commit=git("log", "-1", "--format=%H", "--", "game.gd", "ai/env.py",
                                 "ai/common.py", "ai/splits.json"),
                dirty_tree=bool(dirty) if dirty is not None else None,
                environment=dict(python_version=platform.python_version(),
                                 dependencies="Python standard library", os=platform.platform(),
                                 cpu=platform.processor() or platform.machine(), gpu="unused"))


def conditions(split, seeds, public=True):
    return dict(split=split, open=public, seed_first=seeds[0], seed_last=seeds[-1],
                episodes=len(seeds), evaluation_rng=None, exploration_enabled=False,
                learning_enabled=False, pack=dict(PACK),
                route_rule="UCS days / most oases / lexicographic, reverse on return",
                refill_rule="refill whenever legal", decision_scope="mine or return",
                timing_scope="select_action only, including common actions, excluding trace I/O")


def run_path(folder):
    try:
        return folder.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return "<RUN>"


def manifest(folder, cfg):
    data = load(TEMPLATES / "manifest.json")
    data.update(metadata(), run_id=folder.name, agent="a", variant=cfg.features,
                model_version="linear-q-v1", split_version=cfg.split_version, started_at=_timestamp())
    data["training"].update(training_rng=cfg.seed, seed_first=SPLITS["train"][0],
                            seed_last=SPLITS["train"][-1], loss_definition="0.5 * td_error ** 2",
                            reward_scale=0.0001, target_updates=cfg.updates, duration_seconds=0,
                            hyperparameters=dict(**asdict(cfg), gamma=1, initialization="zero",
                                lr_end=cfg.lr * 0.1, epsilon_decay_fraction=0.8,
                                sampling="uniform with replacement", tie_break=RETURN,
                                action_mask="legal mine choices only"))
    data["validation"].update(seed_first=SPLITS["validation"][0],
                              seed_last=SPLITS["validation"][cfg.validation_games - 1],
                              selection_rule="max mean_score, earliest tie")
    path = run_path(folder)
    flags = " ".join(f"--{k.replace('_', '-')} {v}" for k, v in asdict(cfg).items()
                     if k != "split_version")
    cmd = f'python -m ai.reinforcement.train --run "{path}"'
    data["commands"].update(train_or_solve=f"{cmd} {flags}", resume=f"{cmd} --resume")
    data["artifacts"].update(config_path="config.json", config_sha256=digest(folder / "config.json"),
                             log_path="updates.jsonl", archive_location=path)
    data["trace_coverage"] = "All updates. Replay first and every 1000th completed training episode."
    data["notes"] = ("Update seconds include sampling, environment and TD computation, excluding "
                     "logging, checkpoint I/O and validation. Duration includes validation. "
                     "Training Q values precede the update. Forced returns excluded from choice rates.")
    data["missing_fields"] = []
    data["sessions"] = []
    return data


class Diagnostics:
    """Store sufficient statistics, not the full update stream, in the checkpoint."""

    def __init__(self, run, cfg, model, episode):
        self.run, self.model = run, model
        prior = (run.restored or {}).get("recording")
        if prior:
            self.data = prior
            if self.meta["artifacts"]["config_sha256"] != digest(run.folder / "config.json"):
                raise ValueError("Training configuration changed")
            if self.data["window"]:
                self.flush()
        else:
            self.data = dict(meta=manifest(run.folder, cfg), rows=[], window={}, samples=[])
            if run.step:
                self.meta["missing_fields"].append(f"No diagnostics through legacy step {run.step}")
        self.start = time.monotonic()
        self.elapsed = self.meta["training"]["duration_seconds"]
        self.meta["sessions"].append(dict(session=run.session, started_at=_timestamp(),
                                          from_step=run.step, from_episode=episode,
                                          resumed=run.restored is not None,
                                          revision=self.meta["source_commit"] if not prior
                                          else git("rev-parse", "HEAD")))
        if run.restored:
            task = run.restored["sampler"]["task"]
            self.meta["sessions"][-1].update(restored_seed=task["seed"],
                                              restored_choices=task["choices"])
        else:
            _atomic_json(run.folder / "manifest.json", self.meta)

    @property
    def meta(self):
        return self.data["meta"]

    def sample(self, episode, task, state):
        if state["end"] and (episode == 1 or episode % 1000 == 0):
            self.data["samples"].append(dict(episode=episode, score=state["score"],
                                             **task.state_dict()))

    def observe(self, action, scores, exploratory, epsilon, lr, delta):
        w = self.data["window"]
        if not w:
            w.update(run_id=self.meta["run_id"], session=self.run.session,
                     step_start=self.run.step + 1, epsilon_start=epsilon, lr_start=lr,
                     mine_choices=0, return_choices=0, forced_returns=0, exploratory_choices=0,
                     mean_q_mine=0, mean_q_return=0, mean_abs_td_error=0)
        w.update(epsilon_end=epsilon, lr_end=lr)
        w["mean_abs_td_error"] += abs(delta)
        if MINE not in scores:
            w["forced_returns"] += 1
        else:
            w[action + "_choices"] += 1
            w["exploratory_choices"] += int(exploratory)
            for a in (MINE, RETURN):
                w["mean_q_" + a] += scores[a]

    def flush(self):
        if not self.data["window"]:
            return
        w = self.data["window"].copy()
        w["step_end"] = self.run.step
        w["mean_abs_td_error"] /= w["step_end"] - w["step_start"] + 1
        n = w["mine_choices"] + w["return_choices"]
        for key in ("mean_q_mine", "mean_q_return"):
            w[key] = w[key] / n if n else None
        w["weights_file"] = f"weights/step-{self.run.step:09d}.json"
        path = self.run.folder / w["weights_file"]
        path.parent.mkdir(exist_ok=True)
        _atomic_json(path, self.model.state_dict())
        self.data["rows"].append(w)
        self.data["window"] = {}

    def snapshot(self, episode, skipped):
        stamp = _timestamp()
        t = self.meta["training"]
        t.update(completed_updates=self.run.step, checkpoint_step=self.run.step,
                 observed_at=stamp, duration_seconds=self.elapsed + time.monotonic() - self.start,
                 features=sorted(set().union(*self.model.weights.values())))
        t["hyperparameters"].update(episodes_started=episode, pre_mine_failures=skipped)
        self.meta["sessions"][-1].update(through_step=self.run.step, observed_at=stamp)
        if self.run.step == self.run.target:
            self.meta["finished_at"] = stamp
        return self.data

    def export(self, best):
        folder = self.run.folder
        if self.data["rows"]:
            table(folder, "rl_diagnostics.csv", self.data["rows"])
        if best:
            self.meta["validation"].update(chosen_step_or_candidate=best["metrics"]["step"],
                                           mean_score=best["metrics"]["mean_score"])
            self.meta["artifacts"].update(frozen_model_path="best.json",
                                          frozen_model_sha256=digest(folder / "best.json"))
        self.meta["artifacts"]["outputs"] = sorted(p.name for p in folder.iterdir()
                                                  if p.is_file() and p.name != "manifest.json")
        _atomic_json(folder / "manifest.json", self.meta)
