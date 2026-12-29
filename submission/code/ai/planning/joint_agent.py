"""Full-game adapter for free-purchase / route planning under balanced rules.

This is an extension separate from the fixed-condition mine-decision adapter
in :mod:`ai.planning.agent`.  It plans day-0 purchases, a route through
villages/oases, and a fixed number of mines.  It buys village supplies and
refills at oases as part of the plan.  Plans are chosen with only public
day-0 information; see :mod:`ai.planning.joint`.
"""
from ai.planning.agent import Agent
from ai.planning.joint import JointPlan, choose_joint_plan, village_purchase
from ai.planning.rules import PlanningRules


class JointAgent:
    """Deterministic executor for a :class:`JointPlan` chosen on day 0."""

    def __init__(self, samples=64, max_mines=6, seed=17, *, pre_samples=8,
                 top=32, zf=2.0, zw=2.0, tents=(0, 1), rules=None):
        super().__init__()
        if type(samples) is not int or samples < 1:
            raise ValueError('samples must be a positive integer')
        if type(pre_samples) is not int or pre_samples < 1:
            raise ValueError('pre_samples must be a positive integer')
        if type(top) is not int or top < 1:
            raise ValueError('top must be a positive integer')
        if type(max_mines) is not int or max_mines < 0:
            raise ValueError('max_mines must be a nonnegative integer')
        if rules is not None and not isinstance(rules, PlanningRules):
            raise ValueError('rules must be a PlanningRules instance')
        tents = tuple(tents)
        if not tents or any(t not in (0, 1) for t in tents):
            raise ValueError('tents must be a non-empty sequence of 0/1')
        self.samples = samples
        self.pre_samples = pre_samples
        self.top = top
        self.max_mines = max_mines
        self.seed = seed
        self.zf = zf
        self.zw = zw
        self.tents = tents
        self._rules_input = rules
        self._automatic_rules = rules is None
        self.rules = rules
        self.reset()

    def reset(self):
        self.plan = None
        self.plan_stats = {}
        self.failed = False
        self.returning = False
        self.mined = 0
        self.pending = None
        self.vpending = None
        self.vkey = None
        self._fallback = None
        self.rules = self._rules_input

    def _resolve_rules(self, state):
        if not self._automatic_rules:
            return self._rules_input
        if state.get('rules') == 'balanced':
            return PlanningRules.balanced()
        return PlanningRules()

    def _fallback_action(self, state):
        if self._fallback is None:
            self._fallback = Agent(samples=self.samples, max_mines=max(1, self.max_mines),
                                   seed=self.seed, rules=self._rules_input)
            self._fallback.reset()
        return self._fallback.select_action(state)

    def _plan_action(self, state):
        if state['day'] == 0:
            if self.plan is None:
                self.rules = self._resolve_rules(state)
                stats = {}
                self.plan = choose_joint_plan(
                    state, rules=self.rules, max_mines=self.max_mines,
                    pre_samples=self.pre_samples, samples=self.samples,
                    top=self.top, seed=self.seed, zf=self.zf, zw=self.zw,
                    tents=self.tents, stats=stats)
                self.plan_stats = stats
                if self.plan is None:
                    self.failed = True
                    self.plan_stats['fallback'] = True
                    return self._fallback_action(state)
                self.pending = [('food', self.plan.food), ('water', self.plan.water),
                                ('tent', self.plan.tent), ('compass', self.plan.compass)]
            for i, (item, count) in enumerate(self.pending):
                if count > 0:
                    limit = state['legal']['buy'].get(item, 0)
                    amount = min(count, limit)
                    self.pending[i] = (item, count - amount)
                    if amount:
                        return {'action': 'buy', 'item': item, 'count': amount}
            if 'begin' in state['legal']['actions']:
                return {'action': 'begin'}
            raise RuntimeError('planned purchases do not allow beginning the trip')

        if (self.rules.allow_refill and 'refill' in state['legal']['actions']):
            return {'action': 'refill'}

        if state['pos'] == 48 and not self.returning:
            if self.mined < self.plan.mines and 'mine' in state['legal']['actions']:
                self.mined += 1
                return {'action': 'mine'}
            self.returning = True

        if self.returning and state['pos'] == 0:
            return {'action': 'settle'}

        terrain = state['map']
        pos = state['pos']
        if terrain[pos] == 'village':
            key = (state['day'], pos, self.returning, self.mined)
            if self.vkey != key:
                self.vkey = key
                index = self.plan.path.index(pos)
                water, food = village_purchase(
                    terrain, self.plan.path, index,
                    max(0, self.plan.mines - self.mined), self.returning,
                    state, self.rules, self.plan.zf, self.plan.zw)
                self.vpending = [('water', water), ('food', food)]
            if self.vpending:
                for i, (item, count) in enumerate(self.vpending):
                    if count > 0:
                        limit = state['legal']['buy'].get(item, 0)
                        amount = min(count, limit)
                        self.vpending[i] = (item, count - amount)
                        if amount:
                            return {'action': 'buy', 'item': item, 'count': amount}
                self.vpending = None

        index = self.plan.path.index(pos)
        if self.returning:
            if index == 0:
                return {'action': 'settle'}
            return {'action': 'move', 'target': self.plan.path[index - 1]}
        return {'action': 'move', 'target': self.plan.path[index + 1]}

    def select_action(self, state):
        if self.failed:
            return self._fallback_action(state)
        return self._plan_action(state)
