"""Warm-start the existing Trail trainer on the 1,100 yuan economy."""
import argparse
import hashlib
from pathlib import Path
from unittest.mock import patch

from ai import evaluate
from ai.env import BALANCED_CASH, BALANCED_PRICES, BALANCED_WEIGHTS
from ai.reinforcement import trail
from ai.reinforcement import trail_train as trainer
from ai.env import DesertGoldEnv

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

class BalancedEnv(DesertGoldEnv):
    def reset(self,seed=None,open=False,*,rules="balanced"):
        return super().reset(seed,open,rules=rules)


BASELINE = Path("runs/trail-1221/flex43/best.json")
RULES = dict(name="balanced", cash=BALANCED_CASH, prices=BALANCED_PRICES, weights=BALANCED_WEIGHTS)


def source_hash():
    sources = (Path(__file__),  Path(trainer.__file__),
               Path(trail.__file__), trail.SOURCE, Path("ai/env.py"), Path("ai/tracking.py"))
    return hashlib.sha256(b"".join(path.read_bytes() for path in sources)).hexdigest()


def train(run, *, updates=80000, every=20000, games=1000, seed=43, lr=.018, epsilon=.018,
          stop_after=None, resume=False):
    if RULES["cash"] != 1100:
        raise ValueError("Expected the agreed 1,100 yuan rules")
    if min(every, games) < 1 or not 1 <= (stop_after or updates) <= updates:
        raise ValueError("Invalid checkpoint or development evaluation schedule")
    frozen = trainer.read(BASELINE)
    # Initial weights come from the selected Trail 43 checkpoint. Start a
    # fresh schedule and RNG for continuation under the changed environment.
    prior = frozen["config"]
    cfg = dict(updates=updates, every=every, games=games, seed=seed, lr=lr, epsilon=epsilon,
               penalty=prior["penalty"], visit=prior["visit"], gold=prior["gold"], rules=RULES,
               warm_start=str(BASELINE), warm_start_step=frozen["metrics"]["step"],
               warm_start_sha256=digest(BASELINE), source=source_hash())
    if resume:
        saved = trainer.read(run/"config.json")
        for k in ("rules", "warm_start_sha256", "source"):
            if saved[k] != cfg[k]:
                raise ValueError(f"Cannot resume: {k} has changed")
        cfg = saved
        if stop_after is not None and not 0 < stop_after <= cfg["updates"]:
            raise ValueError("Invalid stop step")
    original = trail.Trail

    def policy(model):
        return original(frozen["model"] if model is None else model, rules="balanced")

    def development_play(agent, environment_seed):
        # The existing trainer evaluates contiguous development scenarios
        # beginning at 50000. Keep these separate from all paired validation.
        with patch.object(evaluate, "DesertGoldEnv", BalancedEnv):
            return evaluate.play(agent, environment_seed, rules="balanced")

    with patch.object(trainer, "Trail", policy), patch.object(trainer, "DesertGoldEnv", BalancedEnv), \
            patch.object(trainer, "play", development_play):
        trainer.train(run, cfg, resume=resume, stop_after=stop_after)
    if digest(BASELINE) != cfg["warm_start_sha256"]:
        raise ValueError("Original frozen checkpoint changed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--updates", type=int, default=80000)
    p.add_argument("--every", type=int, default=20000)
    p.add_argument("--games", type=int, default=1000)
    p.add_argument("--seed", type=int, default=43)
    p.add_argument("--lr", type=float, default=.018)
    p.add_argument("--epsilon", type=float, default=.018)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--stop-after", type=int)
    train(**vars(p.parse_args()))

