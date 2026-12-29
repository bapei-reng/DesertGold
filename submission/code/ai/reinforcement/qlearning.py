"""Linear semi-gradient Q-learning, with no access to simulator internals."""

import math
import random

from ai.common import MINE, RETURN, options
from .features import FEATURE_SETS, extract

SCALE = 10000
VERSION = 1


class LinearQ:
    def __init__(self, group="risk"):
        if group not in FEATURE_SETS:
            raise ValueError(group)
        self.group = group
        self.weights = {MINE: {}, RETURN: {}}

    def values(self, state):
        scores = {}
        for action in options(state):
            features = extract(state, action, self.group)
            weights = self.weights[action]
            scores[action] = sum(weights.get(k, 0.0) * v for k, v in features.items())
        return scores

    def choose(self, state, epsilon=0.0):
        return self.decide(state, epsilon)[0]

    def decide(self, state, epsilon=0.0):
        """Return action, pre-update scores and whether the random branch ran."""
        allowed = options(state)
        if not allowed:
            raise ValueError("Expected a live mine decision")
        scores = self.values(state)
        if epsilon and random.random() < epsilon:
            return random.choice(allowed), scores, len(allowed) > 1
        # options() lists return first, so evaluation ties are deterministic.
        return max(scores, key=scores.get), scores, False

    def update(self, state, action, reward, next_state, done, *, lr, gamma=1.0):
        if action not in options(state):
            raise ValueError("Illegal mine decision")
        x = extract(state, action, self.group)
        w = self.weights[action]
        prediction = sum(w.get(k, 0.0) * v for k, v in x.items())
        continuation = 0.0 if done else max(self.values(next_state).values())
        delta = reward / SCALE + gamma * continuation - prediction
        if not math.isfinite(delta):
            raise ArithmeticError("Non-finite TD error")
        for k, v in x.items():
            w[k] = w.get(k, 0.0) + lr * delta * v
        return delta

    def state_dict(self):
        return dict(version=VERSION, group=self.group,
                    weights={a: dict(w) for a, w in self.weights.items()})

    @classmethod
    def load(cls, data):
        if data.get("version") != VERSION or set(data["weights"]) != {MINE, RETURN}:
            raise ValueError("Invalid Q model version or actions")
        model = cls(data["group"])
        for a, w in data["weights"].items():
            if not all(math.isfinite(v) for v in w.values()):
                raise ValueError("Invalid weight")
            model.weights[a] = dict(w)
        return model
