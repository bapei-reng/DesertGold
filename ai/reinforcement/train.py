"""CPU training for the shared MineTask. Run from the repository root."""

import argparse
import csv
import json
import random
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from ai.common import MineTask
from ai.evaluate import play, summarize
from ai.splits import CONFIG, SPLITS
from ai.tracking import Run, _atomic_json, _timestamp

from .agent import Agent, DEFAULT_RUN
from .features import FEATURE_SETS
from .qlearning import LinearQ


@dataclass(frozen=True)
class Config:
    updates: int = 100_000
    features: str = "risk"
    seed: int = 17
    lr: float = 0.01
    epsilon: float = 1.0
    epsilon_end: float = 0.05
    validate_every: int = 5000
    validation_games: int = 1000
    split_version: int = CONFIG["version"]

    def check(self):
        if self.updates < 1 or self.validate_every < 1:
            raise ValueError("updates and validate-every must be positive")
        if not 1 <= self.validation_games <= len(SPLITS["validation"]):
            raise ValueError("validation-games outside validation split")
        if not 0 < self.lr <= 0.05 or not 0 <= self.epsilon_end <= self.epsilon <= 1:
            raise ValueError("Need 0 < lr <= .05 and 0 <= epsilon-end <= epsilon <= 1")
        if self.split_version != CONFIG["version"]:
            raise ValueError("Seed split version changed")

    def schedule(self, completed):
        frac = completed / max(1, self.updates - 1)
        eps = self.epsilon + (self.epsilon_end - self.epsilon) * min(1.0, frac / 0.8)
        return eps, self.lr * (1 - 0.9 * frac)


def validate(model, games):
    policy = Agent(model)
    rows = [play(policy, seed, open=True) for seed in SPLITS["validation"][:games]]
    return summarize(rows)


def write_curve(folder, curve):
    """Derived table for plotting. The checkpoint holds the authoritative history."""
    temp = folder / "validation.csv.tmp"
    with temp.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(curve[0]))
        writer.writeheader()
        writer.writerows(curve)
    temp.replace(folder / "validation.csv")


def train(folder, cfg, *, resume=False, stop_after=None):
    cfg.check()
    task = MineTask()
    if not resume:
        random.seed(cfg.seed)
    with Run(folder, cfg.updates, resume=resume) as run:
        episode = skipped = 0
        state = None
        best = None
        curve = []
        model = LinearQ(cfg.features)
        if resume:
            data = run.restored
            if data["config"] != asdict(cfg):
                raise ValueError("Use the original run config to resume")
            model = LinearQ.load(data["model"])
            saved = data["sampler"]
            episode, skipped = saved["episode"], saved["skipped"]
            state = task.load_state_dict(saved["task"])
            curve, best = data["curve"], data["best"]
            print(f"Restored step {run.step}, episode {episode}", flush=True)
        else:
            _atomic_json(folder / "config.json", asdict(cfg))

        def snapshot():
            return dict(config=asdict(cfg), model=model.state_dict(), best=best, curve=curve,
                        optimizer=dict(kind="linear_td", completed=run.step),
                        sampler=dict(episode=episode, skipped=skipped, task=task.state_dict()))

        def evaluate_and_save():
            nonlocal best
            metrics = validate(model, cfg.validation_games)
            item = dict(step=run.step, episode=episode, pre_mine_failures=skipped,
                        time=_timestamp(), **metrics)
            curve.append(item)
            if best is None or item["mean_score"] > best["metrics"]["mean_score"]:
                best = dict(config=asdict(cfg), model=model.state_dict(), metrics=item)
            print(f"validation {run.step}/{cfg.updates} score={item['mean_score']:.2f} "
                  f"gold={item['gold_rate']:.1%} death={item['death_rate']:.1%} "
                  f"best_step={best['metrics']['step']}", flush=True)
            # Keep validation metadata consistent with the resume point.
            run.save(snapshot)

        def export():
            if best:
                _atomic_json(folder / "best.json", best)
                write_curve(folder, curve)
            if run.step == cfg.updates:
                _atomic_json(folder / "final.json", dict(config=asdict(cfg),
                             model=model.state_dict(), metrics=curve[-1]))

        # A forced shutdown can leave a checkpoint at a validation boundary.
        def validation_due():
            return (run.step > 0 and (run.step % cfg.validate_every == 0 or run.step == cfg.updates)
                    and (not curve or curve[-1]["step"] != run.step))

        if validation_due():
            evaluate_and_save()
        if resume:
            export()
        start, initial = time.perf_counter(), run.step
        limit = cfg.updates if stop_after is None else min(stop_after, cfg.updates)
        while run.step < limit:
            tick = time.perf_counter()
            while state is None or state["end"]:
                episode += 1
                state = task.reset(random.choice(SPLITS["train"]), open=True)
                if state["end"]:
                    skipped += 1
            epsilon, lr = cfg.schedule(run.step)
            action = model.choose(state, epsilon)
            next_state, reward, done, _ = task.step(action)
            delta = model.update(state, action, reward, next_state, done, lr=lr)
            state = next_state
            run.update(loss=0.5 * delta ** 2, lr=lr, seconds=time.perf_counter() - tick,
                       episode=episode, snapshot=snapshot)
            if run.step == 1 or run.step % 1000 == 0:
                print(f"{_timestamp()} step={run.step}/{run.target} saved={run.saved_step} "
                      f"episode={episode} eps={epsilon:.3f} lr={lr:.6f}", flush=True)
            if validation_due():
                evaluate_and_save()
                export()

        if run.saved_step < run.step:
            run.save(snapshot)
        elapsed = time.perf_counter() - start
        print(f"{_timestamp()} completed={run.step} recoverable={run.saved_step} "
              f"episodes={episode} pre_mine_failures={skipped} "
              f"updates_per_second={(run.step - initial) / max(elapsed, 1e-9):.1f}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--resume", action="store_true", help="restore latest.json and config")
    parser.add_argument("--stop-after", type=int, help="pause at this absolute update, preserving schedule")
    parser.add_argument("--updates", type=int)
    parser.add_argument("--features", choices=FEATURE_SETS)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--lr", type=float)
    parser.add_argument("--epsilon", type=float)
    parser.add_argument("--epsilon-end", type=float)
    parser.add_argument("--validate-every", type=int)
    parser.add_argument("--validation-games", type=int)
    args = parser.parse_args()
    overrides = {k: v for k, v in vars(args).items()
                 if k in Config.__dataclass_fields__ and v is not None}
    if args.stop_after is not None and args.stop_after < 1:
        parser.error("stop-after must be positive")
    if args.resume:
        if overrides:
            parser.error("--resume reads the saved config. Specify just --run and optional --stop-after")
        if not (args.run / "latest.json").is_file():
            parser.error(f"No checkpoint found in {args.run}")
        cfg = Config(**json.loads((args.run / "config.json").read_text(encoding="utf-8")))
    else:
        if (args.run / "updates.jsonl").exists() or (args.run / "latest.json").exists():
            parser.error(f"{args.run} already exists. Use --resume or a fresh --run directory")
        cfg = Config(**overrides)
    train(args.run, cfg, resume=args.resume, stop_after=args.stop_after)


if __name__ == "__main__":
    main()
