"""Full expeditions: plan before shopping, then use frozen linear Q at the mine."""
from functools import lru_cache
from typing import NamedTuple

from ai.common import MINE
from ai.env import NEAR, price
from .agent import Agent
from .supply import enough, weather_rates


def paths(path=(0,)):
    # With two passes each way, one mine and a 12-move return, at most 16
    # outbound moves fit the 35-day limit (feasible lengths are even).
    if path[-1] == 48:
        yield path
        return
    for j in NEAR[path[-1]]:
        if j not in path and len(path) + 12 - j//7 - j%7 <= 16:
            yield from paths(path + (j,))


PATHS = tuple(sorted(paths(), key=lambda path: (len(path), path)))


@lru_cache(maxsize=2048)
def routes(oases):
    # Equal-length paths with the same refill indices have the same estimate.
    # A superset of free refill opportunities weakly dominates a subset.
    unique = {}
    for path in PATHS:
        idx = frozenset(i for i, pos in enumerate(path) if pos in oases)
        unique.setdefault((len(path)-1, idx), path)
    return [(n, tuple(sorted(idx)), path) for (n, idx), path in unique.items()
            if (idx or n == 12) and not any(k == n and idx < extra for k, extra in unique)]


class Plan(NamedTuple):
    outward: tuple
    home: tuple
    food: int
    water: int
    tent: int
    compass: int
    mines: int
    estimate: float


def survival(legs, food, water, hot, storm, capacity):
    """Approximate supply success over legs ending at a refill or at camp."""
    total = legs[-1][0]
    chance = enough(total, food-total-1, storm)
    previous = 0
    for end, gold in legs:
        n = end-previous
        chance *= enough(n, (water-n-1)//2, hot)
        if chance == 0:
            break
        previous = end
        left = max(0, round(food-end*(1+storm)))
        water = min(25, (capacity-gold-10*left)//25)
    return chance


def itinerary(a, stops, b, reverse, mines):
    # A mine consumes two ordinary charges with the same weather. The
    # estimator approximates them as independent. The game charges exactly.
    total = a + b + 2*mines
    return (tuple((i, 0) for i in stops) +
            tuple((total-i, 50*mines) for i in reversed(reverse)) + ((total, 0),))


@lru_cache(maxsize=4096)
def shop(oases, matrix):
    hot, storm = weather_rates(matrix)
    choices = routes(oases)
    best = None
    for a, stops, outward in choices:
        for b, reverse, home in choices:
            for mines in range(1, 31-a-b):
                legs = itinerary(a, stops, b, reverse, mines)
                total = legs[-1][0]
                if any(y[0]-x[0] >= 25 for x, y in zip(((0,0),)+legs, legs)):
                    continue
                gold = 50*mines*price(5+a+b+mines)
                for tent, compass in ((0,1), (0,0), (1,1), (1,0)):
                    capacity = 1000-100*compass-400*tent
                    # A storm can divert an unprotected move. Discount the
                    # plan by a conservative proxy for completing it on course.
                    on_course = 1 if compass else (1-.7*storm)**(a+b)
                    if best and on_course*(gold+10000+capacity) <= best.estimate+10000:
                        continue
                    max_food = min(2*total+1, (capacity-25*(legs[0][0]+1))//10)
                    for food in range(total+1, max_food+1):
                        # Do not pay for water that even an all-hot first leg
                        # cannot consume before a free refill.
                        water = min(25, (capacity-10*food)//25, legs[0][0]*(1 if tent else 3)+1)
                        p = survival(legs, food, water, 0 if tent else hot, storm, capacity)
                        if not p:
                            continue
                        cash = capacity-10*food-25*water
                        score = p*on_course*(gold+cash+10000)-10000
                        if best is None or score > best.estimate:
                            best = Plan(outward, home, food, water, tent, compass, mines, score)
    if best is None:
        # Even if a successful round trip is unlikely, equip for the journey.
        _, _, outward = min(choices, key=lambda c:(c[0], -len(c[1])))
        food, water = max(((f, min(25,(900-10*f)//25)) for f in range(25, 60)),
                          key=lambda fw: min(fw[0]/(1+storm), fw[1]/(1+2*hot)))
        best = Plan(outward, outward, food, water, 0, 1, 1, -10000.)
    return best


@lru_cache(maxsize=64)
def escape_paths(pos):
    """Simple paths to camp with up to four extra moves for water."""
    queue = [(pos,)]
    result = []
    limit = pos//7 + pos%7 + 4
    for path in queue:
        if path[-1] == 0:
            result.append(path)
            continue
        for j in NEAR[path[-1]]:
            if j != 48 and j not in path and len(path)+j//7+j%7 <= limit:
                queue.append(path+(j,))
    return tuple(result)


def emergency_path(s, fallback):
    hot, storm = weather_rates(tuple(map(tuple, s["matrix"])))
    capacity = 1000-100*s["compass"]-400*s["tent"]
    seen = set()
    best, path = -1., fallback
    for route in escape_paths(s["pos"]):
        n = len(route)-1
        if s["day"]+n+sum(s["map"][j]=="pass" for j in route[1:]) > 35:
            continue
        legs = tuple((j,0) for j,v in enumerate(route[1:],1)
                     if s["map"][v]=="oasis" or v==0)
        if legs in seen:
            continue
        seen.add(legs)
        p = survival(legs,s["food"],s["water"],0 if s["tent"] else hot,storm,capacity)
        if not s["compass"]:
            p *= (1-.7*storm)**n
        if p > best:
            best, path = p, route[::-1]
        if p == 1:
            break
    return path


class Voyager(Agent):
    def __init__(self, model, *, threshold=.10, progress=7, records=None):
        super().__init__(model)
        if self.model.group != "supply":
            raise ValueError("Use a frozen supply model")
        if not 0 <= threshold <= 1 or not 6 <= progress <= 11:
            raise ValueError("Use a probability threshold and a minimum distance of 6 to 11")
        self.reset()
        self.threshold = threshold
        self.progress = progress
        self.records = records

    def reset(self):
        super().reset()
        self.plan = None
        self.reached = False
        self.retreat = None
        self.target = None

    def assess(self, s, i):
        p = self.plan
        a, b = len(p.outward)-1-i, len(p.home)-1
        stops = [j-i for j, v in enumerate(p.outward) if j>i and s["map"][v]=="oasis"]
        reverse = [j for j,v in enumerate(p.home) if s["map"][v]=="oasis"]
        hot, storm = weather_rates(tuple(map(tuple, s["matrix"])))
        return survival(itinerary(a, stops, b, reverse, 1), s["food"], s["water"],
                        0 if p.tent else hot, storm, 1000-100*p.compass-400*p.tent)

    def move(self, target):
        self.target = target
        return dict(action="move", target=target)

    def select_action(self, s):
        if self.plan is None:
            if s["day"] != 0 or not s.get("matrix"):
                raise ValueError("Start at day zero with public weather")
            self.plan = shop(frozenset(i for i,t in enumerate(s["map"]) if t=="oasis"),
                             tuple(map(tuple, s["matrix"])))
            self.path = self.plan.home
            if self.records is not None:
                self.records.append(self.plan._asdict())
        if s["day"] == 0:
            for k in ("food", "water", "tent", "compass"):
                n = getattr(self.plan,k)-s[k]
                if n>0:
                    return dict(action="buy",item=k,count=n)
            return dict(action="begin")
        if "refill" in s["legal"]["actions"]:
            return dict(action="refill")
        pos = s["pos"]
        current = self.path if self.returning else self.plan.outward
        if pos not in current and pos != 48:
            # After drifting one cell off course, the intended waypoint
            # remains adjacent. If we landed on the path simply re-index.
            return self.move(self.target)
        if pos == 48:
            if not self.reached:
                self.path = self.plan.home
            self.reached = True
            if MINE in s["legal"]["actions"] and self.choose_at_mine(
                    dict(s, planned_route=self.path)) == MINE:
                return dict(action=MINE)
            self.returning = True
        if not self.returning:
            i = self.plan.outward.index(pos)
            if self.threshold and pos//7+pos%7 >= self.progress:
                chance = self.assess(s,i)
                if chance < self.threshold:
                    self.retreat = (i,s["day"],pos,s["food"],s["water"],chance)
                    self.path = emergency_path(s, self.plan.outward[:i+1])
                    if self.records is not None:
                        self.records[-1]["retreat"] = self.retreat
                        self.records[-1]["escape"] = self.path[::-1]
                    self.returning = True
            if not self.returning:
                return self.move(self.plan.outward[i+1])
        if pos == 0:
            return dict(action="settle")
        return self.move(self.path[self.path.index(pos)-1])
