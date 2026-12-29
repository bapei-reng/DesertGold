"""Frozen Approximate Q at the mine plus a public-weather Bellman planner."""
import ctypes as c
import hashlib
import os
from functools import lru_cache
from pathlib import Path
import subprocess
import tempfile
import weakref

from ai.common import MINE, RETURN
from .agent import Agent

SOURCE = Path(__file__).with_name("horizon.cpp").resolve()
DEFAULT = SOURCE.parents[2] / "runs/tuning-1220/s-fast17/best.json"


@lru_cache(maxsize=1)
def library():
    """Compile once per source revision. Never ship the local binary."""
    folder = SOURCE.parents[2] / "runs" / "native"
    folder.mkdir(parents=True, exist_ok=True)
    name = "horizon-" + hashlib.sha256(SOURCE.read_bytes()).hexdigest()[:20]
    path = folder / (name + (".dll" if os.name == "nt" else ".so"))
    if not path.exists():
        flag = "-static" if os.name == "nt" else "-fPIC"
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            output = Path(tmp) / path.name
            subprocess.run(["g++", "-std=c++17", "-O3", "-shared", flag, "-o",
                            str(output), str(SOURCE)], check=True)
            try:
                output.rename(path)
            except FileExistsError:
                pass  # Another evaluator finished the same build.
    lib = c.CDLL(str(path))
    p, i, f = c.c_void_p, c.c_int, c.c_float
    lib.create_policy.restype = p
    lib.create_policy.argtypes = []
    for fn, args in [(lib.configure, [p, c.POINTER(i), c.POINTER(i), f, f, f, i, i]),
                     (lib.reserve, [p, p, i]), (lib.free_policy, [p]),
                     (lib.decide, [p] + [i] * 6 + [c.POINTER(f)]),
                     (lib.pack, [p, i, f, c.POINTER(f)])]:
        fn.argtypes, fn.restype = args, None
    return lib


def level(x):
    return x // 7 + x % 7


class Summit(Agent):
    blend = .95  # planner share after converting to the linear model's units

    def __init__(self, model=DEFAULT, *, records=None, budgets=tuple(range(60, 481, 60))):
        super().__init__(model)
        if self.model.group != "supply":
            raise ValueError("Use a frozen supply model")
        if any(type(n) is not int or not 20 <= n <= 580 for n in budgets):
            raise ValueError("Invalid village budget")
        self.records = records
        self.budgets = budgets
        self.options = dict(arrival=4000, gold_bonus=1700, extra_loss=22000, detours=1)
        self.lib = library()
        self.plain = self.lib.create_policy()
        weakref.finalize(self, self.lib.free_policy, self.plain)
        self.shop = self.lib.create_policy()
        weakref.finalize(self, self.lib.free_policy, self.shop)
        self.reset()

    def reset(self):
        self.plan = self.retreat = None
        self.returning = False
        self.k = self.reserve = self.topup = 0

    def prepare(self, s):
        if s["day"] or not s.get("matrix"):
            raise ValueError("Start on day zero with public weather")
        codes = {"rock": -1, "cliff": -1, "oasis": 1, "pass": 2, "village": 3}
        terrain = (c.c_int * 49)(*(codes.get(t, 0) for t in s["map"]))
        matrix = (c.c_int * 9)(*sum(s["matrix"], []))
        out = (c.c_float * 3)()
        args = (terrain, matrix, *self.options.values())
        initial = s["initial"][0]
        # A tent uses most of the budget. Compare a base-only tent pack
        # against packs with a possible single village stop.
        self.lib.configure(self.plain, *args, 1)
        self.lib.pack(self.plain, initial, 1, out)
        best, tent = tuple(out), 1
        self.lib.configure(self.plain, *args, 0)
        self.lib.configure(self.shop, *args, 0)
        for cost in (0, *self.budgets):
            if cost:
                self.lib.reserve(self.shop, self.plain, cost)
            self.lib.pack(self.shop if cost else self.plain, initial, 1, out)
            if out[2] > best[2]:
                self.reserve = cost
                best, tent = tuple(out), 0
        if tent:
            self.lib.configure(self.plain, *args, 1)
        elif self.reserve:
            self.lib.reserve(self.shop, self.plain, self.reserve)
        self.plan = dict(food=int(best[0]), water=int(best[1]), compass=1, tent=tent)
        if self.records is not None:
            self.records.append(dict(pack=self.plan, budget=self.reserve, utility=best[2]))

    def choose_at_mine(self, s, out):
        # 47 is the mine's only exit. Use the standard UCS route as a
        # reference for the frozen features. The planner can later reroute.
        t = s["weather"]
        self.raw_q = self.model.values(s)
        self.forecast = {a: out[3 * i + t] / 10000
                         for a, i in ((MINE, 49), (RETURN, 47))}
        self.last_scores = {a: (1 - self.blend) * self.raw_q[a] + self.blend * v
                            for a, v in self.forecast.items()}
        return MINE if self.last_scores[MINE] > self.last_scores[RETURN] else RETURN

    def select_action(self, s):
        if self.plan is None:
            self.prepare(s)
        if not s["day"]:
            for item, count in self.plan.items():
                if s[item] < count:
                    return dict(action="buy", item=item, count=count - s[item])
            return dict(action="begin")
        if self.topup:
            n, self.topup = self.topup, 0
            return dict(action="buy", item="food", count=n)
        if "refill" in s["legal"]["actions"]:
            return dict(action="refill")
        pos = s["pos"]
        if pos == 48:
            self.returning = True
        if self.returning and pos == 0:
            return dict(action="settle")
        out = (c.c_float * 160)()
        for _ in range(2):
            phase = 1 + s["gold"] // 50 if self.returning else 0
            self.lib.decide(self.shop if self.reserve else self.plain, pos, phase,
                            self.k, s["food"], s["water"], s["weather"], out)
            target = int(out[156])
            if target != 50:
                break
            self.retreat = {k: s[k] for k in ("pos", "day", "food", "water")}
            if self.records is not None:
                self.records[-1]["retreat"] = self.retreat
            self.returning = True
        if target >= 52:
            # Water first, then as much food as fits the chosen budget.
            w = target - 52
            f = min((self.reserve - 50*w)//20, (1000 - s["load"] - 25*w)//10, 63 - s["food"])
            self.reserve = 0
            if w:
                self.topup = f
                return dict(action="buy", item="water", count=w)
            return dict(action="buy", item="food", count=f)
        if pos == 48 and MINE in s["legal"]["actions"]:
            if self.choose_at_mine(s, out) == MINE:
                return dict(action=MINE)
            target = 47
        if target not in s["legal"]["moves"]:
            raise RuntimeError((pos, target, self.k, phase, s["day"]))
        self.k += int((level(target) > level(pos)) == self.returning)
        return dict(action="move", target=target)
