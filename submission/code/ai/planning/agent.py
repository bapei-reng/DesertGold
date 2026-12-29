"""Planning agent comparing sampled fixed-return plans at each mine decision."""
from ai.common import FixedAgent, route
from ai.planning.navigation import next_step
from ai.planning.rules import PlanningRules
from ai.planning.value import estimate_adaptive, estimate_plans


class Agent(FixedAgent):
    placeholder = False

    def __init__(self, samples=256, max_mines=3, seed=17, *, rules=None,
                 path=None, weather_model=None, method='fixed'):
        super().__init__()
        if type(samples) is not int or samples < 1:
            raise ValueError('samples must be a positive integer')
        if type(max_mines) is not int or max_mines < 1:
            raise ValueError('max_mines must be a positive integer')
        if method not in ('fixed', 'adaptive'):
            raise ValueError('method must be fixed or adaptive')
        if method == 'adaptive' and samples < 2:
            raise ValueError('adaptive planning needs at least two samples')
        self.samples = samples
        self.max_mines = max_mines
        self.seed = seed
        self.method = method
        self._automatic_rules = rules is None
        self.rules = rules if rules is not None else PlanningRules()
        if not isinstance(self.rules, PlanningRules):
            raise ValueError('rules must be a PlanningRules instance')
        self.path = tuple(path) if path is not None else None
        self.weather_model = weather_model

    def reset(self):
        super().reset()
        self.last_estimates = None
        if self.weather_model is not None:
            self.weather_model.reset()

    def choose_at_mine(self, state):
        if 'mine' not in state['legal']['actions']:
            self.last_estimates = None
            return 'return'
        rules = self.rules
        if self._automatic_rules and state.get('rules') == 'balanced':
            rules = PlanningRules(tent_weight=140, compass_weight=40)
        estimator = estimate_adaptive if self.method == 'adaptive' else estimate_plans
        plans = estimator(state, max_mines=self.max_mines,
                          samples=self.samples, seed=self.seed,
                          rules=rules, path=self.path,
                          weather_model=self.weather_model)
        self.last_estimates = plans
        # max preserves insertion order in a tie, so fewer mines are preferred.
        best = max(plans, key=lambda count: plans[count].mean_score)
        return 'mine' if best else 'return'

    def select_action(self, state):
        """Full-game adapter; the mining decision itself only needs state."""
        if state['day'] == 0:
            return super().select_action(state)
        if (self.rules.allow_refill and state['water'] < self.rules.refill_target
                and 'refill' in state['legal']['actions']):
            return {'action': 'refill'}
        if state['pos'] == 48:
            if not self.returning and self.choose_at_mine(state) == 'mine':
                return {'action': 'mine'}
            self.returning = True
        if self.returning and state['pos'] == 0:
            return {'action': 'settle'}
        if not state['compass']:
            if self.path is not None:
                raise ValueError('custom fixed paths require a compass')
            goal = 0 if self.returning else 48
            return {'action': 'move', 'target': next_step(tuple(state['map']), state['pos'],
                                                          goal, self.rules.pass_days)}
        path = self.path if self.path is not None else route(state['map'])
        try:
            index = path.index(state['pos'])
        except ValueError as exc:
            raise ValueError('current position is not on the configured path') from exc
        return {'action': 'move', 'target': path[index - 1 if self.returning else index + 1]}
