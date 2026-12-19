"""B's integration example. Replace the stub with a planner or trained regressor."""
from ai.common import FixedAgent


class Agent(FixedAgent):
    placeholder = True  # Set to False once the real policy is ready.

    def choose_at_mine(self, state):
        return super().choose_at_mine(state)
