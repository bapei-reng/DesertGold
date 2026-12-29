"""Optional risk-aware Voyager. Uses public observations only."""
from functools import lru_cache

from ai.common import MINE, RETURN
from ai.env import price, region
from .supply import weather_rates
from .voyager import Voyager, Plan, PATHS, escape_paths, routes, shop, survival, itinerary


def advance(distribution, matrix, days):
    p, q, r = distribution
    a, b, c = matrix
    for _ in range(days):
        p, q, r = ((p*a[j]+q*b[j]+r*c[j])/20 for j in range(3))
    return p, q, r


def forecast(s, home, mine):
    """Expected terminal score for returning immediately or after one mine.

    Propagate observed regional weather forward. Within a contiguous region
    retain the previous landing weather; on region changes use its latest
    visible observation. Assume compass movement, no village purchases.
    """
    matrix = s["matrix"]
    hot = 1 if s["weather"] == 1 and not s["tent"] else 0
    food = s["food"] - mine * (2 + 2*(s["weather"] == 2))
    water = s["water"] - mine * (2 + 4*hot)
    gold = s["gold"] + 50*mine
    room = 1000 - 100*s["compass"] - 400*s["tent"] - gold
    seen = dict(enumerate((0, w) for w in s["initial"]))
    for event in s["history"]:
        seen[region(event["pos"])] = event["day"], event["weather"]
    seen[region(s["pos"])] = s["day"], s["weather"]
    day = s["day"] + mine
    steps = []
    prior = None
    for pos in home[-2::-1]:
        terrain = s["map"][pos]
        reg = region(pos)
        if reg == prior:
            rows = transition
        else:
            observed, weather = seen[reg]
            one_hot = tuple(int(j==weather) for j in range(3))
            rows = [advance(one_hot, matrix, day-observed)]*3
        steps.append((rows, terrain=="oasis"))
        span = 2 if terrain=="pass" else 1
        day += span
        prior = reg
        transition = [advance([v/20 for v in row], matrix, span-1) for row in matrix]
    if day > 35:
        return -1., 0.
    hot_cost = 1 if s["tent"] else 3

    @lru_cache(None)
    def prob(i, f, w, prev):
        if i == len(steps):
            return 1.
        if f <= len(steps)-i:
            return 0.
        if f > 2*(len(steps)-i) and w > hot_cost*(len(steps)-i):
            return 1.
        rows, refill = steps[i]
        total = 0.
        for sky, weight in enumerate(rows[prev]):
            if not weight:
                continue
            nf = f - 1 - (sky==2)
            nw = w - (hot_cost if sky==1 else 1)
            if nf <= 0 or nw <= 0:
                continue
            if refill:
                nw = max(nw, min(25, (room-10*nf)//25))
            total += weight*prob(i+1, nf, nw, sky)
        return total

    chance = prob(0, food, water, 0)
    prob.cache_clear()
    return chance*(1+(gold*price(day)+s["money"])/10000)-1, chance


@lru_cache(maxsize=2048)
def exits(oases, checkpoint):
    unique = {}
    for path in escape_paths(checkpoint):
        stops = tuple(i for i, pos in enumerate(path[1:], 1) if pos in oases)
        unique.setdefault((len(path)-1, stops), path)
    return sorted(unique)


@lru_cache(maxsize=4096)
def reserve_plan(oases, matrix, progress):
    """On low-value maps compare outbound alternatives with a safe exit.
    The full itinerary still leads to the mine. Reassess only after progress."""
    old = shop(oases, matrix)
    if old.estimate > -8500:
        return old
    hot, storm = weather_rates(matrix)
    best, result = -float("inf"), old
    tested = set()
    b, reverse, home = min(routes(oases), key=lambda t:(t[0],-len(t[1])))
    for path in PATHS:
        a = len(path)-1
        i = next(k for k,j in enumerate(path) if j//7+j%7>=progress)
        if i != progress:
            continue
        stops = tuple(j for j,v in enumerate(path) if v in oases)
        key = a, stops, path[i]
        if key in tested:
            continue
        tested.add(key)
        early = tuple((j,0) for j in stops if j<=i)
        onward = tuple((j,0) for j in stops+(a,))
        # Use the shortest feasible inbound leg, subject to the same deadline.
        through = itinerary(a, stops, b, reverse, 1)
        for n, waypoints in exits(oases,path[i]):
            if n > progress and not waypoints:
                continue
            legs = early+tuple((i+j,0) for j in waypoints+(n,))
            for food in (27,30,32,35,37,40,42,45,47,50):
                water = min(25, (900-food*10)//25, onward[0][0]*3+1)
                if water <= legs[0][0]:
                    continue
                safe = survival(legs, food, water, hot, storm, 900)
                reach = survival(onward,food,water,hot,storm,900)
                loaded = survival(through,food,water,hot,storm,900)
                objective = 10000*safe + 17000*loaded + 240*reach - 15*(a-12) - 10*(n-i)
                if objective > best:
                    best = objective
                    result = Plan(path,home,food,water,0,1,1,loaded*14000-10000)
    return result


@lru_cache(maxsize=4096)
def alternatives(pos, oases):
    paths = {}
    for route in escape_paths(pos):
        stops = tuple(i for i, p in enumerate(route[1:],1) if p in oases)
        if not stops and len(route)>pos//7+pos%7+1:
            continue
        # Index by refill pattern, first region and duration. Only this
        # day's local weather is known with certainty.
        key = len(route), stops, region(route[1])
        paths.setdefault(key,route[::-1])
    return tuple(paths.values())


def safer_leg(s, original, visited):
    if s["water"] > 3*(len(original)-1) and s["food"] > 2*(len(original)-1):
        return original
    best, chance = forecast(s, original, 0)
    if chance >= .995:
        return original
    oases = frozenset(i for i,t in enumerate(s["map"]) if t=="oasis")
    current = original
    for home in alternatives(s["pos"],oases):
        if home == original or not visited.isdisjoint(home[:-1]):
            continue
        value, _ = forecast(s, home, 0)
        if value > best + .002:
            best, current = value, home
    return current


class Ranger(Voyager):
    """Keep the frozen policy and combine its Q scores with model-based estimates."""
    blend = .85

    def __init__(self, model, *, threshold=.25, progress=7, records=None):
        if progress < 7:
            raise ValueError("Minimum retreat distance is seven")
        super().__init__(model, threshold=threshold, progress=progress, records=records)

    def reset(self):
        super().reset()
        self.visited = set()
        self.raw_q = self.lookahead = None

    def select_action(self, s):
        if self.plan is None:
            if s["day"] != 0 or not s.get("matrix"):
                raise ValueError("Start at day zero with public weather")
            self.plan = reserve_plan(frozenset(i for i,t in enumerate(s["map"]) if t=="oasis"),
                                     tuple(map(tuple,s["matrix"])), self.progress)
            self.path = self.plan.home
            if self.records is not None:
                self.records.append(self.plan._asdict())
        if (self.returning and s["compass"] and s["pos"] not in (0,48)
                and "refill" not in s["legal"]["actions"]):
            self.visited.add(s["pos"])
            old = self.path[:self.path.index(s["pos"])+1]
            self.path = safer_leg(s,old,self.visited)
            if old != self.path and self.records is not None:
                self.records[-1].setdefault("replans", []).append(
                    dict(day=s["day"], pos=s["pos"], food=s["food"], water=s["water"],
                         old=old[::-1], new=self.path[::-1]))
        return super().select_action(s)

    def choose_at_mine(self, state):
        values = [forecast(state, self.path, mine) for mine in (0,1)]
        self.raw_q = self.model.values(state)
        self.lookahead = dict(zip((RETURN,MINE), values))
        self.last_scores = {a:(1-self.blend)*q+self.blend*self.lookahead[a][0]
                            for a,q in self.raw_q.items()}
        return max(self.last_scores, key=self.last_scores.get)
