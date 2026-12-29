"""Resource feasibility features derived only from public weather and terrain."""
from functools import lru_cache
from math import comb

from ai.env import region


@lru_cache(maxsize=4096)
def weather_rates(matrix):
    # Approximate long-run frequencies, independent of unrevealed weather.
    a, b, c = matrix
    p = q = r = 1 / 3
    for _ in range(14):
        p, q, r = ((p*a[i] + q*b[i] + r*c[i])/20 for i in range(3))
    return q, r


@lru_cache(maxsize=32768)
def enough(n, budget, p):
    """Binomial approximation for at most budget costly landings in n moves."""
    if budget < 0:
        return 0.
    if budget >= n:
        return 1.
    return min(1., sum(comb(n, j)*p**j*(1-p)**(n-j) for j in range(budget+1)))


def feasible(n, budget, p, first):
    if first is None:
        return enough(n, budget, p)
    return (1-first)*enough(n-1, budget, p) + first*enough(n-1, budget-1, p)


def supply_features(s, mine, food, water, sale, home, stops, value):
    matrix = tuple(map(tuple, s["matrix"]))
    hot, storm = weather_rates(matrix)
    today = s["weather"]
    # First landing takes place today for return, tomorrow after one more mine.
    if region(home[0]) == region(s["pos"]):
        h, t = (matrix[today][1]/20, matrix[today][2]/20) if mine else (
            float(today == 1), float(today == 2))
    else:
        h, t = hot, storm
    if s["tent"]:
        h = hot = 0.
    n = len(home)
    pf = feasible(n, food - n - 1, storm, t)
    pw = 1.
    start = 0
    gold = s["gold"] + 50*mine
    for end in stops:
        length = end-start
        pw *= feasible(length, (water-length-1)//2, hot, h if not start else None)
        # At an oasis, approximate remaining load using expected food consumption.
        left = max(0, round(food-end*(1+storm)))
        water = min(25, (1000 - 100*s["compass"] - 400*s["tent"] - gold - 10*left)//25)
        start = end
    live = pf*pw
    scaled = min(1., value/15000)
    return dict(p_food=pf, p_water=pw, p_both=live, unsafe=1-live,
                safe_value=live*scaled, risky_value=(1-live)*scaled,
                no_gold_safe=live*float(gold == 0), high_confidence=live**3,
                possible_gain=live*min(1., max(0, 35-sale)/4),
                weather_hot=hot, weather_storm=storm)
