"""Conservative proof that every candidate return plan must exhaust supplies."""
from ai.common import route


def unavoidable_death(state, rules, max_mines, path=None):
    """Prove a tie at death score, or return False without making a claim.

    This applies only to deterministic compass routes. It never accesses
    future weather. A generous time bound avoids conflating timeout and death.
    """
    if not state['compass'] or state['pos'] != 48:
        return False
    if path is None:
        path = route(state['map'])
    else:
        from ai.env import NEAR
        if (len(path) < 2 or any(type(p) is not int or not 0 <= p < 49 for p in path)
                or len(set(path)) != len(path) or path[0] != 0 or path[-1] != 48
                or any(b not in NEAR[a] for a, b in zip(path, path[1:]))):
            raise ValueError('path must be an adjacent traversable path from base to mine')
    moves = tuple(reversed(path[:-1]))
    days = sum(rules.pass_days if state['map'][p] == 'pass' else 1 for p in moves)
    if state['day'] + max_mines + days > rules.deadline:
        return False

    # Even the most favorable weather must consume at least this much.
    food_needed = len(moves) * min(rules.food_consumption)
    if state['food'] <= food_needed:
        return True
    water_cost = min(rules.water_with_tent if state['tent'] else rules.water_consumption)
    # One consumption happens per move action (a pass costs two calendar days
    # but still only one consumption). Survival is checked on arrival before
    # any oasis refill. Assume each oasis refills to the full target; if even
    # that fails to carry us through a segment, death is unavoidable.
    supply, segment = state['water'], 0
    for pos in moves:
        segment += 1
        if rules.allow_refill and state['map'][pos] == 'oasis':
            if supply <= segment * water_cost:
                return True
            supply, segment = rules.refill_target, 0
    return supply <= segment * water_cost
