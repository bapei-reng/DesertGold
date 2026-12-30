"""Replanning baseline using estimated consumption and supply-point detours."""
import heapq
import itertools
import math
from client import Expedition


def shortest_paths(board):
    """Shortest travel time from each traversable cell, counting pass tiles."""
    paths = {}
    for start in range(49):
        if board[start] in ('rock', 'cliff'):
            continue
        queue = [(0, start, ())]
        best = {start: 0}
        while queue:
            cost, pos, path = heapq.heappop(queue)
            if cost != best[pos]:
                continue
            paths[start, pos] = path
            for nxt in (pos - 7, pos + 1, pos + 7, pos - 1):
                if not 0 <= nxt < 49 or abs(nxt % 7 - pos % 7) > 1:
                    continue
                if board[nxt] in ('rock', 'cliff'):
                    continue
                new_cost = cost + (2 if board[nxt] == 'pass' else 1)
                if new_cost < best.get(nxt, float('inf')):
                    best[nxt] = new_cost
                    heapq.heappush(queue, (new_cost, nxt, path + (nxt,)))
    return paths


def region(pos):
    return int(pos >= 21) * 2 + int(pos % 7 >= 4)


def candidate_routes(state, paths, goal, max_stops=2):
    """Enumerate shortest segments through up to two supply locations."""
    start, board = state['pos'], state['map']
    stops = [i for i, tile in enumerate(board)
             if tile in ('village', 'oasis') and i != start and i != goal]
    sequences = [()] + [(i,) for i in stops]
    if max_stops == 2:
        sequences += list(itertools.permutations(stops, 2))
    seen = set()
    for via in sequences:
        pos = start
        route = ()
        for dst in via + (goal,):
            segment = paths.get((pos, dst))
            if segment is None:
                break
            route += segment
            pos = dst
        else:
            if route not in seen:
                seen.add(route)
                yield route


def estimate(state, moves, mine_at=None):
    """Estimate one complete route. Future weather uses fixed average costs.

    The next move uses observed weather only when its region is currently visible.
    This approximation never reads the game's hidden weather sequence.
    """
    board = state['map']
    food, water, money = float(state['food']), float(state['water']), state['money']
    gold, day, pos = state['gold'], state['day'], state['pos']
    equipment = 400 * state['tent'] + 100 * state['compass']
    actions = []
    arrival = state['arrival']

    def supply():
        nonlocal food, water, money, arrival
        mass = equipment + gold + 10 * food + 25 * water
        if board[pos] == 'oasis' and arrival:
            amount = min(25 - water, max(0, math.floor((1000 - mass) / 25)))
            if amount >= 1:
                water += amount
                actions.append(('refill', {}))
            arrival = False
        if board[pos] == 'village':
            # Reserve enough food for the remaining actions, then fill water.
            desired_food = min(100, max(0, math.ceil(1.35 * (35 - day) + 2 - food)))
            buy_food = min(desired_food, money // 20, max(0, math.floor((1000 - (equipment + gold + 10 * food + 25 * water)) / 10)))
            if buy_food:
                food += buy_food
                money -= buy_food * 20
                actions.append(('buy', {'item': 'food', 'count': buy_food}))
            buy_water = min(max(0, math.floor(25 - water)), money // 50,
                            max(0, math.floor((1000 - (equipment + gold + 10 * food + 25 * water)) / 25)))
            if buy_water:
                water += buy_water
                money -= buy_water * 50
                actions.append(('buy', {'item': 'water', 'count': buy_water}))

    def consume(target, mining=False):
        nonlocal food, water, day
        # Use today's observation for the current region on the first action.
        if sum(a[0] in ('move', 'mine') for a in actions) == 1 and region(target) == state['region']:
            weather = state['weather']
            f = 2 if weather == 2 else 1
            w = 3 if weather == 1 and not state['tent'] else 1
        else:
            f = 1.35
            w = 1.0 if state['tent'] else 1.7
        food -= f * (2 if mining else 1)
        water -= w * (2 if mining else 1)
        day += 1 if mining or board[target] != 'pass' else 2
        return food > 0 and water > 0 and day <= 35

    supply()
    for target in moves:
        arrival = False
        actions.append(('move', {'target': target}))
        if not consume(target):
            return None
        pos = target
        arrival = board[pos] == 'oasis'
        supply()
        if mine_at is not None and pos == mine_at:
            if equipment + gold + 50 + food * 10 + water * 25 > 1000:
                return None
            gold += 50
            actions.append(('mine', {}))
            if not consume(pos, True):
                return None
            mine_at = None
    if mine_at is not None or day > 35:
        return None
    # Prefer expected score, with small margins breaking ties.
    price = 100 - max(0, day - 29) * 10
    return (money + gold * price + 0.05 * (food + water), actions)


def choose_action(state, paths, returning=False):
    if state['pos'] == 0 and returning:
        return ('settle', {}), True
    if not returning:
        # Plan a full round trip. At the mine evaluate one mining action.
        if state['pos'] == 48:
            f = 2 * (2 if state['weather'] == 2 else 1)
            w = 2 * (3 if state['weather'] == 1 and not state['tent'] else 1)
            if 'mine' in state['legal']['actions'] and state['food'] > f and state['water'] > w:
                after = dict(state, food=state['food'] - f, water=state['water'] - w,
                             gold=state['gold'] + 50, day=state['day'] + 1, arrival=False)
                if any(estimate(after, back) is not None for back in candidate_routes(after, paths, 0)):
                    return ('mine', {}), True
            returning = True
        else:
            best = None
            for outbound in candidate_routes(state, paths, 48, max_stops=1):
                proxy = dict(state, pos=48)
                for back in candidate_routes(proxy, paths, 0, max_stops=1):
                    trial = estimate(state, outbound + back, mine_at=48)
                    if trial and trial[1] and (best is None or trial[0] > best[0]):
                        best = trial
            if best:
                return best[1][0], False
            returning = True
    if state['pos'] == 0:
        return ('settle', {}), True
    best = None
    for back in candidate_routes(state, paths, 0):
        trial = estimate(state, back)
        if trial and trial[1] and (best is None or trial[0] > best[0]):
            best = trial
    if best:
        return best[1][0], True
    # No estimated safe route exists. Continue toward home as an emergency.
    route = paths.get((state['pos'], 0), ())
    if 'refill' in state['legal']['actions']:
        return ('refill', {}), True
    if route:
        return ('move', {'target': route[0]}), True
    return ('stay', {}), True


def run(seed=None, purchases=None, verbose=True):
    env = Expedition()
    try:
        state = env.act('reset', **({'seed': seed} if seed is not None else {}))
        if purchases is None:
            purchases = [('compass', 1), ('food', 40), ('water', 18)]
        for item, count in purchases:
            state = env.act('buy', item=item, count=count)
        state = env.act('begin')
        paths = shortest_paths(state['map'])
        returning = False
        while not state['end']:
            (action, params), returning = choose_action(state, paths, returning)
            state = env.act(action, **params)
        if verbose:
            print('seed:', state.get('seed'), 'end:', state['end'], 'score:', state['score'], 'gold:', state['gold'])
        return state
    finally:
        env.close()


if __name__ == '__main__':
    import sys
    run(int(sys.argv[1]) if len(sys.argv) > 1 else None)
