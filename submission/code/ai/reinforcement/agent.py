"""Frozen A policy used by the common evaluator and the Godot adapter."""
import json
from pathlib import Path

from ai.common import FixedAgent
from .qlearning import LinearQ

DEFAULT_RUN = Path("runs/aq-17")


class Agent(FixedAgent):
    def __init__(self, model=None):
        super().__init__()
        if isinstance(model, LinearQ):
            self.model = LinearQ.load(model.state_dict())
        else:
            path = Path(model) if model is not None else DEFAULT_RUN / "best.json"
            if not path.is_file():
                raise FileNotFoundError(f"{path} missing. Run python -m ai.reinforcement.train "
                                        "or specify the path to best.json")
            data = json.loads(path.read_text(encoding="utf-8"))
            self.model = LinearQ.load(data["model"])

    def choose_at_mine(self, state):
        action, self.last_scores, _ = self.model.decide(state)
        return action
