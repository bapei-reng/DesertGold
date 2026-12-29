"""Shared controlled experiment: everyone uses the same pack and route."""

from functools import lru_cache
from heapq import heappop, heappush

from .env import NEAR, DesertGoldEnv

PACK = (("food", 40), ("water", 20), ("compass", 1))
MINE = "mine"
RETURN = "return"


def route(terrain):
    """UCS from camp to mine. Break equal-day ties in favor of more oasis visits."""
    return _route(tuple(terrain))


@lru_cache(maxsize=2048)
def _route(terrain):
    queue = [(0, 0, (0,))]
    seen = set()
    while queue:
        days, penalty, path = heappop(queue)
        pos = path[-1]
        if pos in seen:
            continue
        seen.add(pos)
        if pos == 48:
            return path
        for target in NEAR[pos]:
            if target not in seen:
                heappush(queue, (days + (2 if terrain[target] == "pass" else 1),
                                 penalty - (terrain[target] == "oasis"), path + (target,)))
    raise RuntimeError("No route to mine")


def options(state):
    """Choices for the controlled task. 'return' commits to the full trip home."""
    if state["end"] or state["pos"] != 48:
        return ()
    return (RETURN, MINE) if MINE in state["legal"]["actions"] else (RETURN,)


class FixedAgent:
    """Baseline. Override choose_at_mine to change only the stopping decision."""

    def __init__(self, count=3):
        self.count = count

    def reset(self):
        self.returning = False

    def choose_at_mine(self, state):
        return MINE if state["gold"] < self.count * 50 else RETURN

    def select_action(self, state):
        if state["day"] == 0:
            for k, n in PACK:
                if state[k] < n:
                    return dict(action="buy", item=k, count=n - state[k])
            return dict(action="begin")
        if "refill" in state["legal"]["actions"]:
            return dict(action="refill")
        if state["pos"] == 48:
            choices = options(state)
            choice = self.choose_at_mine(state) if MINE in choices else RETURN
            if choice not in choices:
                raise ValueError(f"Invalid mining decision: {choice!r}")
            if choice == MINE:
                return dict(action="mine")
            self.returning = True
        if self.returning and state["pos"] == 0:
            return dict(action="settle")
        path = route(state["map"])
        i = path.index(state["pos"])
        return dict(action="move", target=path[i - 1 if self.returning else i + 1])


class CashAgent:
    """Sanity check for a legal degenerate policy."""

    def reset(self):
        pass

    def select_action(self, state):
        if state["day"] == 0:
            for k in ("food", "water"):
                if not state[k]:
                    return dict(action="buy", item=k)
            return dict(action="begin")
        return dict(action="settle")


class MineTask:
    """Training wrapper. Same transitions as FixedAgent, including failures on the way out."""

    def __init__(self):
        self.env = DesertGoldEnv()
        self._driver = FixedAgent(count=0)

    def reset(self, seed, open=True):
        self._driver.reset()
        s = self.env.reset(seed, open=open)
        self._seed, self._open, self._choices = self.env._seed, open, []
        while not s["end"] and s["pos"] != 48:
            s, *_ = self.env.step(self._driver.select_action(s))
        self._state = s
        return self.env.get_observation()

    def state_dict(self):
        """Trainer-only restart data. Never expose this to the policy."""
        return dict(seed=self._seed, open=self._open, choices=list(self._choices))

    def load_state_dict(self, saved):
        state = self.reset(saved["seed"], open=saved["open"])
        for choice in saved["choices"]:
            state, *_ = self.step(choice)
        return state

    def step(self, choice):
        s = self._state
        if choice not in options(s):
            raise ValueError(f"Expected one of {options(s)}")
        start = s["day"]
        if choice == MINE:
            result = self.env.step(dict(action="mine"))
        else:
            while not s["end"]:
                result = self.env.step(self._driver.select_action(s))
                s = result[0]
        s, reward, done, info = result
        self._choices.append(choice)
        self._state = self.env.get_observation()
        span = sum(e["span"] for e in s["history"] if e["day"] >= start)
        return s, reward, done, dict(info, day_delta=s["day"] - start, span=span)
