"""Connect the shared solver to DesertGoldEnv observations and actions."""

import ctypes as c
import weakref

from .native import library

VARIANTS = {"bellman-score": 0, "bellman-risk": 7000}
VILLAGE_BUDGETS = (0, 60, 120, 200, 300, 420)
TERRAIN_CODES = {"rock": -1, "cliff": -1, "oasis": 1, "pass": 2, "village": 3}
HOME, MINE, MINE_EXIT = 0, 48, 47
DIG, RETREAT, BUY_WATER = 49, 50, 52
BEST_ACTION = 156


def level(pos):
    row, col = divmod(pos, 7)
    return row + col


class BellmanPolicy:
    """Use one frozen objective throughout all stages of a game."""

    def __init__(self, variant="bellman-score"):
        self.extra_death_penalty = VARIANTS[variant]
        self.lib = library()
        self.plain = self.lib.create_policy()
        self.shop = self.lib.create_policy()
        weakref.finalize(self, self.lib.free_policy, self.plain)
        weakref.finalize(self, self.lib.free_policy, self.shop)
        self.reset()

    def reset(self):
        self.plan = None
        self.returning = False
        self.detours = self.reserve = self.pending_food = 0

    def _prepare(self, state):
        if (state.get("rules") != "balanced" or state["day"] != 0
                or state["money"] != 1100 or not state.get("matrix")):
            raise ValueError("Start a balanced game with 1100 cash and public weather.")

        terrain = (c.c_int * 49)(*(TERRAIN_CODES.get(tile, 0) for tile in state["map"]))
        matrix = (c.c_int * 9)(*(value for row in state["matrix"] for value in row))
        # Arrival bonus, gold bonus, extra death penalty, detour limit.
        settings = (terrain, matrix, 0, 0, self.extra_death_penalty, 1)
        initial_weather = state["initial"][0]
        result = (c.c_float * 3)()
        best_score = float("-inf")
        for tent in (1, 0):
            self.lib.configure(self.plain, *settings, tent)
            self.lib.configure(self.shop, *settings, tent)
            for budget in VILLAGE_BUDGETS:
                if budget:
                    self.lib.reserve(self.shop, self.plain, budget)
                self.lib.pack(self.shop if budget else self.plain, initial_weather, 1, result)
                food, water, score = result
                if score > best_score:
                    best_score = score
                    self.reserve = budget
                    self.plan = dict(food=int(food), water=int(water), compass=1, tent=tent)

        tent = self.plan["tent"]
        self.lib.configure(self.plain, *settings, tent)
        if self.reserve:
            self.lib.configure(self.shop, *settings, tent)
            self.lib.reserve(self.shop, self.plain, self.reserve)

    def _decide(self, state, result):
        phase = 1 + state["gold"] // 50 if self.returning else 0
        self.lib.decide(self.shop if self.reserve else self.plain, state["pos"], phase,
                        self.detours, state["food"], state["water"], state["weather"], result)
        return int(result[BEST_ACTION])

    def select_action(self, state):
        if self.plan is None:
            self._prepare(state)
        if state["day"] == 0:
            for item, count in self.plan.items():
                if state[item] < count:
                    return dict(action="buy", item=item, count=count - state[item])
            return dict(action="begin")
        if self.pending_food:
            food, self.pending_food = self.pending_food, 0
            return dict(action="buy", item="food", count=food)

        legal = state["legal"]
        if "refill" in legal["actions"]:
            return dict(action="refill")
        pos = state["pos"]
        if pos == MINE:
            self.returning = True
        if pos == HOME and self.returning:
            return dict(action="settle")

        result = (c.c_float * 160)()
        target = self._decide(state, result)
        if target == RETREAT:
            self.returning = True
            target = self._decide(state, result)
        if target >= BUY_WATER:
            water = target - BUY_WATER
            food = min((self.reserve - 50 * water) // 20,
                       (1000 - state["load"] - 25 * water) // 10, 63 - state["food"])
            self.reserve = 0
            if water:
                self.pending_food = food
                return dict(action="buy", item="water", count=water)
            return dict(action="buy", item="food", count=food)
        if pos == MINE and "mine" in legal["actions"]:
            # Preserve the evaluated policy's mine tie-break in favor of returning.
            weather = state["weather"]
            if result[3 * DIG + weather] > result[3 * MINE_EXIT + weather]:
                return dict(action="mine")
            target = MINE_EXIT
        if target not in legal["moves"]:
            raise RuntimeError(f"Planner returned illegal move {target} from {pos}.")
        self.detours += int((level(target) > level(pos)) == self.returning)
        return dict(action="move", target=target)
