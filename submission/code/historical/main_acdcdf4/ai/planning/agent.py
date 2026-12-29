"""Planning agent comparing sampled fixed-return plans at each mine decision."""
from ai.common import FixedAgent
from ai.planning.value import estimate_plans


class Agent(FixedAgent):
    placeholder = False

    def __init__(self, samples=256, max_mines=3, seed=17):
        super().__init__()
        if type(samples) is not int or samples < 1:
            raise ValueError('samples must be a positive integer')
        if type(max_mines) is not int or max_mines < 1:
            raise ValueError('max_mines must be a positive integer')
        self.samples = samples
        self.max_mines = max_mines
        self.seed = seed

    def choose_at_mine(self, state):
        if 'mine' not in state['legal']['actions']:
            return 'return'
        plans = estimate_plans(state, max_mines=self.max_mines,
                               samples=self.samples, seed=self.seed)
        # max preserves insertion order in a tie, so fewer mines are preferred.
        best = max(plans, key=lambda count: plans[count].mean_score)
        return 'mine' if best else 'return'
