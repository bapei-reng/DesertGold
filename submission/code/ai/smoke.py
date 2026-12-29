"""Quick shared integration check. Never trains, writes a file or opens the game."""

from .common import CashAgent, FixedAgent, MineTask, MINE, RETURN, options
from .evaluate import play
from .splits import SPLITS


def main():
    seed = SPLITS["demo"][0]
    if play(CashAgent(), seed)["score"] != 965:
        raise RuntimeError("Cash-out sanity check failed")
    task = MineTask()
    s = task.reset(seed, open=True)
    if s["pos"] != 48 or s["day"] != 15:
        raise RuntimeError("Unexpected arrival")
    print(f"seed={seed} mine day={s['day']} food={s['food']} water={s['water']}")
    for choice in [MINE, MINE, MINE, RETURN]:
        if choice not in options(s):
            raise RuntimeError(f"Unavailable action: {choice}")
        s, r, done, info = task.step(choice)
        print(f"{choice:6s} day={s['day']} gold={s['gold']} reward={r} span={info['span']}")
    if not done or r != 10500 or r != play(FixedAgent(), seed)["score"]:
        raise RuntimeError("Mismatch between mine task and full replay")
    print("PASS: cash=965, fixed=10500")


if __name__ == "__main__":
    main()
