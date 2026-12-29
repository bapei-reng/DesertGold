"""Python port of game.gd. Keep the simulator's hidden state out of agents."""

import secrets

from .contracts import step_result

MASK = (1 << 32) - 1
UNITS = {"food": 10, "water": 25, "tent": 400, "compass": 100}
BALANCED_PRICES = {"food": 10, "water": 25, "tent": 150, "compass": 60}
BALANCED_WEIGHTS = {"food": 10, "water": 25, "tent": 140, "compass": 40}
BALANCED_CASH = 1100
NAMES = dict(food="食物", water="水", tent="帐篷", compass="指南针")
CAP = dict(food=100, water=25, tent=1, compass=1)
FIXED = {0: "base", 48: "mine", 8: "rock", 16: "rock", 29: "rock",
         32: "rock", 40: "cliff", 41: "cliff", 46: "pass", 47: "pass"}


def region(pos):
    return 2 * (pos >= 21) + (pos % 7 >= 4)


def neighbors(pos):
    # Order affects the outcome of a storm, even when the set is identical.
    return [i for i in (pos - 7, pos + 1, pos + 7, pos - 1)
            if 0 <= i < 49 and abs(i % 7 - pos % 7) <= 1
            and FIXED.get(i) not in ("rock", "cliff")]


NEAR = tuple(tuple(neighbors(i)) for i in range(49))


def price(day):
    return 100 - max(0, day - 29) * 10


def _stream(seed):
    def pick(n):
        nonlocal seed
        seed = (seed + 0x6D2B79F5) & MASK
        x = ((seed ^ (seed >> 15)) * (seed | 1)) & MASK
        x = (x ^ (x + ((x ^ (x >> 7)) * (x | 61)))) & MASK
        return ((x ^ (x >> 14)) * n) >> 32
    return pick


def _integer(x):
    return type(x) in (float, int) and abs(x) <= MASK and int(x) == x


def _copy_history(history):
    return [dict(e, extra=e["extra"].copy()) for e in history]


class DesertGoldEnv:
    """Call reset before step. Only return independent, JSON-compatible observations."""

    def reset(self, seed=None, open=False, *, rules="classic"):
        if seed is None:
            seed = secrets.randbits(32)
        if not _integer(seed) or type(open) is not bool:
            raise ValueError("Expected an integer seed and boolean open flag")
        if rules not in ("classic", "balanced"):
            raise ValueError("Expected classic or balanced rules")
        self._prices = BALANCED_PRICES if rules == "balanced" else UNITS
        self._weights = BALANCED_WEIGHTS if rules == "balanced" else UNITS
        self._seed = int(seed) & MASK
        pick = _stream(self._seed ^ 19350478)
        terrain = [FIXED.get(i, "sand") for i in range(49)]
        pool = [i for i in range(49) if i not in FIXED]
        counts = [1 + pick(3), 1 + pick(3)]
        for kind, count in zip(("village", "oasis"), counts):
            for _ in range(count):
                terrain[pool.pop(pick(len(pool)))] = kind
        self._matrix = []
        for _ in range(3):
            a = 1 + pick(16)
            b = 1 + pick(19 - a)
            self._matrix.append([a, b, 20 - a - b])
        self._days = [[pick(3) for _ in range(4)]]
        drift = _stream(pick(1 << 32))
        self._drifts = [0.0]
        for _ in range(35):
            row = []
            for weather in self._days[-1]:
                a, b, _ = self._matrix[weather]
                r = pick(20)
                row.append(0 if r < a else 1 if r < a + b else 2)
            self._days.append(row)
            self._drifts.append(drift(1 << 32) / (1 << 32))
        self._g = dict(open=open, map=terrain, day=0, pos=0, money=1000,
                       food=0, water=0, gold=0, tent=0, compass=0,
                       end="", score=None, arrival=False, history=[], extras=[])
        if rules == "balanced":
            self._g.update(rules=rules, money=BALANCED_CASH)
        return self.get_observation()

    def _mass(self):
        g = self._g
        return g["gold"] + sum(g[item] * weight for item, weight in self._weights.items())

    def _sky(self, pos):
        return self._days[self._g["day"]][region(pos)]

    def get_score(self):
        return self._g["score"]

    def get_legal_actions(self):
        g = self._g
        legal = dict(moves=[], buy={}, actions=[])
        if g["end"]:
            return legal
        place = g["map"][g["pos"]]
        room = 1000 - self._mass()
        rate = 2 if place == "village" else 1
        for item, weight in self._weights.items():
            if place == "base" or (place == "village" and item in ("food", "water")):
                legal["buy"][item] = min(g["money"] // (self._prices[item] * rate),
                                         room // weight, CAP[item] - g[item])
        actions = legal["actions"]
        if g["day"] == 0:
            if g["food"] and g["water"]:
                actions.append("begin")
        else:
            legal["moves"] = list(NEAR[g["pos"]])
            actions.append("stay")
            if place == "base":
                actions.append("settle")
            if place == "mine" and room >= 50:
                actions.append("mine")
            if g["arrival"] and g["water"] < 25 and room >= 25:
                actions.append("refill")
        return legal

    def get_observation(self):
        g = self._g
        v = dict(g, map=g["map"].copy(), history=_copy_history(g["history"]),
                 extras=g["extras"].copy(), weather=self._sky(g["pos"]),
                 region=region(g["pos"]), load=self._mass(), price=price(g["day"]),
                 legal=self.get_legal_actions())
        if g["open"]:
            v.update(matrix=[row.copy() for row in self._matrix],
                     initial=self._days[0].copy())
        if g["end"]:
            v["seed"] = self._seed
        return v

    def _record(self, message, span):
        g = self._g
        event = {k: g[k] for k in ("day", "pos", "food", "water", "gold", "money")}
        event.update(span=span, weather=self._sky(g["pos"]), action=message,
                     extra=g["extras"], load=self._mass())
        g["history"].append(event)
        g["extras"] = []

    def step(self, action):
        """Return observation, raw reward, done, info. Illegal actions leave state intact."""
        if not isinstance(action, dict):
            raise ValueError("Expected an action dictionary")
        g = self._g
        legal = self.get_legal_actions()
        a = action.get("action")
        day = g["day"]
        if a == "buy":
            item, n = action.get("item"), action.get("count", 1)
            if not (isinstance(item, str) and _integer(n)
                    and 1 <= n <= legal["buy"].get(item, 0)):
                raise ValueError(f"Illegal purchase: {action}")
            n = int(n)
            cost = self._prices[item] * n * (2 if g["map"][g["pos"]] == "village" else 1)
            g["money"] -= cost
            g[item] += n
            g["extras"].append(f"购买{NAMES[item]} × {n}，支出 {cost} 元")
        elif a == "move":
            target = action.get("target")
            if not _integer(target) or target not in legal["moves"]:
                raise ValueError(f"Illegal move: {action}")
            self._advance(a, int(target))
        elif a not in legal["actions"]:
            raise ValueError(f"Illegal action: {action}")
        elif a == "begin":
            self._record("完成整备", 0)
            g["day"] = 1
        elif a == "refill":
            n = min(25 - g["water"], (1000 - self._mass()) // 25)
            g["water"] += n
            g["arrival"] = False
            g["extras"].append(f"绿洲取水 {n} 份")
        elif a == "settle":
            g["score"] = g["money"] + g["gold"] * price(day)
            g["end"] = "已结算"
            self._record(f"结算 {g['score']} 元", 1)
        else:
            self._advance(a)
        return step_result(self.get_observation(), day, a)

    def _advance(self, action, target=None):
        g = self._g
        day = g["day"]
        g["arrival"] = False
        span, msg = 1, "原地停留"
        if action == "move":
            msg = f"行进至 {divmod(target, 7)}"
            if not g["compass"] and self._sky(target) == 2:
                opts = (target,) + NEAR[target]
                target = opts[int(self._drifts[day] * len(opts))]
                msg += f" 风暴落点 {divmod(target, 7)}"
            g["pos"] = target
            g["arrival"] = g["map"][target] == "oasis"
            if g["map"][target] == "pass":
                span = 2
        elif action == "mine":
            g["gold"] += 50
            msg = "采金 50 磅"
        factor = 2 if action == "mine" else 1
        weather = self._sky(g["pos"])
        food = factor * (2 if weather == 2 else 1)
        water = factor * (3 if weather == 1 and not g["tent"] else 1)
        g["food"] = max(0, g["food"] - food)
        g["water"] = max(0, g["water"] - water)
        self._record(f"{msg} · 消耗 {food} 食 {water} 水", span)
        if not g["food"] or not g["water"]:
            g.update(end="给养耗尽", score=-10000)
        elif day + span > 35:
            g.update(day=35, end="超时未结算", score=0)
        else:
            g["day"] += span
