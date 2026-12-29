"""Replay requests in game.gd, without loading the game UI or a player save."""
import argparse
import json
import random
import subprocess
import tempfile
from pathlib import Path

from ai.common import FixedAgent
from ai.env import DesertGoldEnv


def requests(count):
    rng = random.Random(17)
    env = DesertGoldEnv()
    for seed in [20261124, *range(count)]:
        agent = FixedAgent()
        agent.reset()
        public = bool(seed % 2) or seed == 20261124
        s = env.reset(seed, open=public)
        yield dict(action="reset", seed=seed, open=public), True, s
        yield dict(action="move", target=1), False, s
        if seed % 4 in (1, 2):
            # Include non-compass trips and revisit villages or oases.
            for item, n in (("food", 30), ("water", 20)):
                q = dict(action="buy", item=item, count=n)
                s, *_ = env.step(q)
                yield q, True, s
            q = dict(action="begin")
            s, *_ = env.step(q)
            yield q, True, s
        while not s["end"]:
            if seed % 4 in (0, 3):
                q = agent.select_action(s)
            elif "refill" in s["legal"]["actions"]:
                q = dict(action="refill")
            elif s["legal"]["buy"].get("water", 0) and s["pos"] != 0:
                q = dict(action="buy", item="water", count=1)
            elif rng.random() < 0.2:
                q = dict(action="stay")
            else:
                q = dict(action="move", target=rng.choice(s["legal"]["moves"]))
            s, *_ = env.step(q)
            yield q, True, s


def balance_requests():
    env = DesertGoldEnv()
    for rules in ("balanced", "classic"):
        s = env.reset(20261124, open=True, rules=rules)
        yield dict(action="reset", seed=20261124, open=True, rules=rules), True, s
        yield dict(action="reset", rules="unknown"), False, s
        pack = (("food", 40), ("water", 16)) if rules == "balanced" else (
            ("food", 30), ("water", 8))
        for item, count in (*pack, ("tent", 1), ("compass", 1)):
            q = dict(action="buy", item=item, count=count)
            s, *_ = env.step(q)
            yield q, True, s
        yield dict(action="buy", item="water", count=1), False, s
        for q in (dict(action="begin"), dict(action="move", target=1),
                  dict(action="buy", item="food", count=1), dict(action="move", target=0),
                  dict(action="settle")):
            if q["action"] == "buy" and not s["legal"]["buy"].get("food"):
                yield q, False, s
            else:
                s, *_ = env.step(q)
                yield q, True, s


def check(engine, count):
    folder = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        actions, output = root / "requests.jsonl", root / "states.jsonl"
        with actions.open("w", encoding="utf-8") as f:
            for action, _, _ in all_requests(count):
                print(json.dumps(action), file=f)
        cmd = [str(engine.resolve()), "--headless", "--log-file", str(root / "engine.log"),
               "--script", str(folder / "replay.gd"), "--",
               str(folder.parents[1] / "game.gd"), str(actions), str(output)]
        subprocess.run(cmd, check=True, timeout=120)
        with output.open(encoding="utf-8") as f:
            for i, (q, valid, expected) in enumerate(all_requests(count), 1):
                ok, actual = json.loads(next(f))
                if ok != valid or expected != actual:
                    keys = [k for k in expected.keys() | actual.keys()
                            if k not in actual or k not in expected or expected[k] != actual[k]]
                    raise AssertionError(f"request {i}: {q}, ok={ok}, mismatched fields: {keys}")
            if f.readline():
                raise AssertionError("Unexpected extra response from Godot")
        print(f"PASS: {count + 3} games, {i} responses match game.gd")


def all_requests(count):
    yield from requests(count)
    yield from balance_requests()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path, help="Path to the Godot 4.5 executable")
    parser.add_argument("--count", type=int, default=100)
    args = parser.parse_args()
    check(args.engine, args.count)
