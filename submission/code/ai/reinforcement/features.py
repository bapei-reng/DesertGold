"""Visible, bounded features for the two decisions at the mine."""

from ai.common import MINE, route
from ai.env import price

from .supply import supply_features

FEATURE_SETS = ("basic", "route", "risk", "supply")


def clip(x):
    return max(-1.0, min(1.0, x))


def extract(s, action, group):
    """The Q model keeps a separate weight vector for each action.

    For mine, measure the resources left if we mine today and leave tomorrow.
    This is a feature, not a commitment: the next state still permits mining.
    """
    if group not in FEATURE_SETS:
        raise ValueError(f"Unknown feature set {group}")
    gold = s["gold"]
    hot, storm = s["weather"] == 1, s["weather"] == 2
    x = dict(bias=1.0, time=(35 - s["day"]) / 35, water=s["water"] / 25,
             food=s["food"] / 40, gold=clip(gold / 300),
             spare=(1000 - s["load"]) / 1000, hot=float(hot), storm=float(storm))
    if group == "basic":
        return x

    terrain = s["map"]
    path = s.get("planned_route") or route(terrain)
    home = path[-2::-1]  # exclude the mine, include camp
    days = sum(2 if terrain[i] == "pass" else 1 for i in home)
    # Each move consumes only once. On reaching water, the player must still be alive.
    stops = [n for n, i in enumerate(home, 1) if terrain[i] == "oasis"] + [len(home)]
    first = stops[0]
    longest_later = max((b - a for a, b in zip(stops, stops[1:])), default=0)
    mine = int(action == MINE)
    food = s["food"] - mine * (4 if storm else 2)
    water = s["water"] - mine * (6 if hot and not s["tent"] else 2)
    sale = s["day"] + days + mine
    value = (gold + 50 * mine) * price(sale) if sale <= 35 else 0
    x.update(first_leg=first / len(home), later_leg=longest_later / len(home),
             no_refill=float(len(stops) == 1), slack=clip((35 - sale) / 6),
             late=float(sale > 35), sale_value=clip(value / 12500),
             food_margin=clip((food - len(home)) / 12),
             water_margin=clip((water - first) / 12))
    if group == "route":
        return x

    # Empirical frequencies from visible landing records, not B's weather predictor.
    history = [e["weather"] for e in s["history"] if e["span"] > 0]
    history.append(s["weather"])
    p_hot = history.count(1) / len(history)
    p_storm = history.count(2) / len(history)
    water_rate = 1 if s["tent"] else 1 + 2 * p_hot
    # After the first oasis assume a full refill. This is an optimistic estimate.
    f = food - len(home) * (1 + p_storm)
    w = min(water - first * water_rate, 25 - longest_later * water_rate)
    margin = min(f, w)
    x.update(hot_rate=p_hot, storm_rate=p_storm,
             min_food_fail=float(food <= len(home)), min_water_fail=float(water <= first),
             instant_fail=float(min(food, water) <= 0),
             expected_food=clip(f / 8), expected_water=clip(w / 8),
             bottleneck=clip(margin / 5), surplus=clip(max(0, margin) / 6),
             viable_value=x["sale_value"] * clip((margin + 3) / 6))
    # Local indicators let a linear model learn sharp changes near resource boundaries.
    for threshold in (-3, 0, 3):
        x[f"margin_gt_{threshold}"] = float(margin > threshold)
    if group == "supply":
        if not s.get("matrix"):
            raise ValueError("Supply features require the public weather matrix")
        # Reduce the influence of correlated raw features on the linear TD step.
        x = {k: v * .15 for k, v in x.items()}
        x["bias"] = 1.
        x.update(supply_features(s, mine, food, water, sale, home, stops, value))
    return x
