"""Online semi-gradient Q-learning over travel options, with exact episode recovery."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import time

from ai.env import DesertGoldEnv
from ai.evaluate import play, summarize
from ai.splits import SPLITS
from ai.tracking import Run, _atomic_json, _timestamp
from .trail import Trail, SOURCE


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def schedule(cfg, step):
    fraction = min(1., step / cfg["updates"])
    return (.001 + cfg["epsilon"] * max(0., 1.-fraction/.72)**2,
            cfg["lr"] * (1. - .96*fraction))


def train(folder, cfg, resume=False, stop_after=None):
    if cfg["updates"] < 1 or not 0 < cfg["lr"] <= .5 or not 0 <= cfg["epsilon"] < 1:
        raise ValueError("Invalid training schedule")
    policy = Trail(None)
    env = DesertGoldEnv()
    random.seed(cfg["seed"])
    with Run(folder, cfg["updates"], resume=resume) as run:
        episodes = completed = 0
        seed = state = choice = best = None
        actions, curve = [], []
        if resume:
            data = run.restored
            if data["config"] != cfg:
                raise ValueError("Resume with the original training configuration and source")
            best, curve = data["best"], data["curve"]
            policy.weights = [data["model"][k] for k in policy.state_dict()]
            sampler = data["sampler"]
            episodes, completed = sampler["episodes"], sampler["completed"]
            seed, actions, choice = sampler["seed"], sampler["actions"], sampler["choice"]
            if choice is not None:
                state = env.reset(seed, open=True)
                policy.pool(state)
                for a in actions:
                    state, *_ = env.step(a)
                for k, v in sampler["flags"].items():
                    setattr(policy, k, v)
            print("restored", run.step, "episode", episodes, flush=True)
        else:
            _atomic_json(folder/"config.json", cfg)

        def snapshot():
            return dict(model=policy.state_dict(), config=cfg, curve=curve, best=best,
                        optimizer=dict(kind="normalized_linear_td", step=run.step,
                                       schedule=schedule(cfg, run.step)),
                        sampler=dict(seed=seed, episodes=episodes, completed=completed,
                            actions=actions, choice=choice,
                            flags={k: getattr(policy, k) for k in ("home","reached","retreat")}))

        def assess():
            nonlocal best
            frozen = Trail(policy.state_dict())
            games = [play(frozen, s) for s in range(50000, 50000+cfg["games"])]
            row = dict(step=run.step, train_episodes=episodes, **summarize(games))
            curve.append(row)
            rank = row["mean_score"] - max(0., row["death_rate"]-.04)*18000
            if best is None or rank > best["rank"]:
                best = dict(model=policy.state_dict(), rank=rank, metrics=row, config=cfg)
            run.save(snapshot)
            _atomic_json(folder/"curve.json", curve)
            _atomic_json(folder/"best.json", best)
            print(_timestamp(), "step/saved", run.step, "score", round(row["mean_score"],1),
                  "mine", row["mine_rate"], "gold", row["gold_rate"], "death", row["death_rate"],
                  "weights", [round(x,3) for x in policy.weights], flush=True)

        def due():
            return run.step and (run.step == run.target or run.step % cfg["every"] == 0) and (
                not curve or curve[-1]["step"] != run.step)
        if due():
            assess()
        while run.step < min(stop_after or run.target, run.target):
            tick = time.perf_counter()
            eps, lr = schedule(cfg, run.step)
            if choice is None:
                policy.reset()
                episodes += 1
                seed = random.randrange(100000, SPLITS["train"].stop)
                actions = []
                state = env.reset(seed, open=True)
                choice = policy.pool(state, random.random() < eps)
            current = choice
            policy.commit(state, current)
            while True:
                a = policy.automatic(state)
                if not a:
                    break
                actions.append(a)
                state, raw, done, _ = env.step(a)
                if done:
                    break
            reward = raw / 10000.
            if done:
                completed += 1
                if raw < 0:
                    reward -= cfg["penalty"]
                elif state["end"] == "已结算":
                    reward += cfg["visit"] * policy.reached + cfg["gold"] * bool(state["gold"])
                choice = None
            else:
                next_eps, _ = schedule(cfg, run.step+1)
                choice = policy.pool(state, random.random() < next_eps)
            # The behavior option was selected before the preceding update.
            # Always recompute its current prediction. Gamma=1 for this finite task.
            x = current["x"]
            pred = sum(w*v for w, v in zip(policy.weights, x))
            nxt = 0. if done else choice["best"]
            td = reward + nxt - pred
            if not math.isfinite(td):
                raise ArithmeticError("Nonfinite TD error")
            rate = lr / max(1., sum(v*v for v in x))
            policy.weights = [w + rate*td*v for w, v in zip(policy.weights, x)]
            run.update(loss=.5*td*td, lr=rate, seconds=time.perf_counter()-tick, episode=episodes,
                       snapshot=snapshot, metrics=dict(seed=seed, stage=current["stage"],
                           action=current["option"]["target"], td=td, q=pred, max_next=nxt,
                           epsilon=eps, explored=current["explore"], reward=reward, raw=raw, done=done))
            if run.step == 1:
                _atomic_json(folder/"first.json", read(run.path))
            if run.step % 5000 == 0:
                run.save(snapshot)
                print(_timestamp(), "step/saved", run.step, "episodes", episodes, flush=True)
            if due():
                assess()
        if run.saved_step != run.step:
            run.save(snapshot)
        if run.step == run.target:
            _atomic_json(folder/"final.json", dict(model=policy.state_dict(), config=cfg, metrics=curve[-1]))
        print(_timestamp(), "completed", run.step, "recoverable", run.saved_step, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--stop-after", type=int)
    p.add_argument("--updates", type=int, default=100000)
    p.add_argument("--seed", type=int, default=17)
    p.add_argument("--games", type=int, default=300)
    p.add_argument("--every", type=int, default=20000)
    p.add_argument("--epsilon", type=float, default=.055)
    p.add_argument("--lr", type=float, default=.06)
    p.add_argument("--penalty", type=float, default=1.5)
    p.add_argument("--visit", type=float, default=.2)
    p.add_argument("--gold", type=float, default=.08)
    cfg = vars(p.parse_args())
    folder, resume, stop = (cfg.pop(k) for k in ("run", "resume", "stop_after"))
    if resume:
        cfg = read(folder/"config.json")
    cfg["source"] = hashlib.sha256(b"".join(path.read_bytes() for path in
        (SOURCE, SOURCE.with_name("trail.py"), Path(__file__)))).hexdigest()
    train(folder, cfg, resume, stop)


if __name__ == "__main__":
    main()
