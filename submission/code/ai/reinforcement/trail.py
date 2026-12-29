"""Trail: shared linear action values for the entire trip, learned from experience."""
import ctypes as c
import hashlib
import json
import math
import os
import random
import subprocess
import tempfile
import weakref
from functools import lru_cache
from pathlib import Path

from ai.env import BALANCED_PRICES, BALANCED_WEIGHTS
from .supply import weather_rates

SOURCE = Path(__file__).with_name("trail_features.cpp").resolve()
FEATURES = ("exposure", "covered_assets", "safe_cash", "safe", "safe_visit", "safe_gold",
            "supply_uncertainty", "extra_load_margin")
FIELDS = ("target", "food", "water", "tent", "v_food", "v_water", "shop_step", "loads", "goal")
DEFAULT = Path("runs/trail-1221/main/best.json")


@lru_cache(None)
def library():
    folder = SOURCE.parents[2] / "runs" / "native"
    folder.mkdir(parents=True, exist_ok=True)
    name = "trail-" + hashlib.sha256(SOURCE.read_bytes()).hexdigest()[:20]
    path = folder / (name + (".dll" if os.name == "nt" else ".so"))
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            output = Path(tmp) / path.name
            subprocess.run(["g++", "-std=c++17", "-O3", "-shared", "-Wall", "-Wextra",
                            "-static" if os.name == "nt" else "-fPIC", "-o",
                            str(output), str(SOURCE)], check=True)
            try:
                output.rename(path)
            except FileExistsError:
                pass
    lib = c.CDLL(str(path))
    p, ints, doubles = c.c_void_p, c.POINTER(c.c_int), c.POINTER(c.c_double)
    for fn, args, result in [(lib.new_agent, [], p), (lib.release, [p], None),
                             (lib.configure_equipment, [p] + [c.c_int]*4, None),
                             (lib.prepare, [p, ints] + [c.c_double]*4 + [ints], None),
                             (lib.choose, [p, ints, doubles, c.c_uint, doubles], c.c_int)]:
        fn.argtypes, fn.restype = args, result
    return lib


def distance(pos):
    return pos // 7 + pos % 7


class Trail:
    def __init__(self, model=DEFAULT, *, rules="classic"):
        if rules not in ("classic", "balanced"):
            raise ValueError("Expected classic or balanced rules")
        self.rules = rules
        data = json.loads(Path(model).read_text(encoding="utf-8"))["model"] if isinstance(
            model, (Path, str)) else model
        self.weights = [0.] * len(FEATURES) if data is None else [data[k] for k in FEATURES]
        if not all(map(math.isfinite, self.weights)):
            raise ValueError("Invalid Q weights")
        self.lib = library()
        self.ptr = self.lib.new_agent()
        weakref.finalize(self, self.lib.release, self.ptr)
        if self.rules == "balanced":
            self.lib.configure_equipment(self.ptr, BALANCED_PRICES["compass"], BALANCED_PRICES["tent"],
                                         BALANCED_WEIGHTS["compass"], BALANCED_WEIGHTS["tent"])
        self.reset()

    def state_dict(self):
        return dict(zip(FEATURES, self.weights))

    def reset(self):
        self.started = self.home = self.reached = False
        self.pending = []
        self.retreat = self.decision = None

    def pool(self, s, explore=False):
        if not self.started:
            if s["day"] or not s.get("matrix"):
                raise ValueError("Start on day zero with public weather")
            if s.get("rules", "classic") != self.rules:
                raise ValueError("Trail and the game must use the same economy")
            m = tuple(map(tuple, s["matrix"]))
            terrain = (c.c_int*49)(*({"oasis": 1, "village": 2}.get(k, 0) for k in s["map"]))
            hot, storm = weather_rates(m)
            self.lib.prepare(self.ptr, terrain, hot, storm,
                             .45*m[1][1]/20+.55*hot, .45*m[2][2]/20+.55*storm,
                             (c.c_int*9)(*sum(m, ())))
            self.started = True
        pos = s["pos"]
        if pos == 48:
            self.reached = True
        values = (c.c_int*12)(pos, s["day"], s["food"], s["water"], s["tent"], s["money"],
                             s["gold"]//50, s["weather"], self.home, s["money"] >= 20,
                             "mine" in s["legal"]["actions"], self.reached)
        if not (0 <= pos < 49 and 0 <= s["gold"] <= 300):
            raise ValueError("Invalid state")
        out = (c.c_double*54)()
        seed = random.randrange(1, 2**32) if explore else 0
        count = self.lib.choose(self.ptr, values, (c.c_double*8)(*self.weights), seed, out)
        if not count:
            raise RuntimeError("No travel options")
        start = 36 if explore else 0
        choice = dict(zip(FIELDS, map(int, out[start:start+9])))
        stage = ("pack" if not s["day"] else "mine" if pos == 48 else
                 "village" if s["map"][pos] == "village" and s["money"] >= 20
                 else "home" if self.home else "out")
        return dict(stage=stage, option=choice, count=count, q=out[start+9],
                    x=out[start+10:start+18], best=out[9], explore=explore,
                    alternative_x=out[28:36] if out[27] > -1e20 else None,
                    alternative=out[27] if out[27] > -1e20 else None,
                    alternative_target=int(out[18]) if out[27] > -1e20 else None)

    def commit(self, s, choice):
        opt = choice["option"]
        pos = s["pos"]
        if not s["day"]:
            pack = dict(food=opt["food"], water=opt["water"], compass=1, tent=opt["tent"])
            self.pending = [dict(action="buy", item=k, count=v) for k, v in pack.items() if v]
            self.pending.append(dict(action="begin"))
        else:
            if opt["shop_step"] == 0:
                for item in ("water", "food"):
                    n = opt["v_"+item]
                    if n:
                        self.pending.append(dict(action="buy", item=item, count=n))
            if opt["goal"] == distance(pos) and not self.home and pos != 48:
                self.retreat = {k: s[k] for k in ("pos", "day", "food", "water")}
                self.home = True
            if pos == 48 and opt["target"] == 48:
                self.pending.append(dict(action="mine"))
            else:
                if pos == 48:
                    self.home = True
                self.pending.append(dict(action="move", target=opt["target"]))

    def automatic(self, s):
        if self.pending:
            return self.pending.pop(0)
        if "refill" in s["legal"]["actions"]:
            return dict(action="refill")
        if self.home and s["pos"] == 0:
            return dict(action="settle")

    def select_action(self, s):
        self.decision = None
        action = self.automatic(s)
        if action:
            return action
        self.decision = self.pool(s)
        self.commit(s, self.decision)
        return self.automatic(s)
