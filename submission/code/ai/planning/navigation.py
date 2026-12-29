"""Route selection used after movement is displaced by a sandstorm."""
from functools import lru_cache
from heapq import heappop, heappush

from ai.env import NEAR


@lru_cache(maxsize=2048)
def shortest_path(terrain, start, destination, pass_days=2):
    """Return a full minimum-time route, breaking ties by path."""
    queue, seen = [(0, (start,))], set()
    while queue:
        cost, path = heappop(queue)
        pos = path[-1]
        if pos in seen:
            continue
        seen.add(pos)
        if pos == destination:
            return path
        for target in NEAR[pos]:
            if target not in seen:
                heappush(queue, (cost + (pass_days if terrain[target] == 'pass' else 1),
                                 path + (target,)))
    raise ValueError('destination unreachable')


def next_step(terrain, start, destination, pass_days=2):
    """Return the first step of a minimum-time route, breaking ties by path."""
    path = shortest_path(terrain, start, destination, pass_days)
    return path[1] if len(path) > 1 else None
