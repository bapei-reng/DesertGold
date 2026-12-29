"""Both teams implement Agent. No simulator reference or evaluation seed is passed."""

from math import isclose, isfinite
from typing import Literal, Protocol


class Agent(Protocol):
    def reset(self) -> None:
        """Clear episode memory, preserving learned weights."""
        ...

    def select_action(self, state: dict) -> dict:
        """Return a legal client.py action. Evaluation must not train."""
        ...


class MineAgent(Agent, Protocol):
    def choose_at_mine(self, state: dict) -> Literal["mine", "return"]: ...


class WeatherModel(Protocol):
    def reset(self) -> None: ...

    def predict(self, state: dict, horizon: int = 1) -> list[list[float]]:
        """4 regions x 3 probabilities for day + horizon, using observations so far.

        Repeated calls with the same observation must not apply the evidence twice.
        """
        ...


def validate_forecast(rows):
    """Check the wire format shared by the two agents, including probability scale."""
    if len(rows) != 4:
        raise ValueError("Expected four regions NW, NE, SW, SE")
    for row in rows:
        if (len(row) != 3 or not all(isfinite(x) and 0 <= x <= 1 for x in row)
                or not isclose(sum(row), 1, abs_tol=1e-6)):
            raise ValueError("Expected [clear, hot, storm] probabilities summing to 1")


def step_result(state, previous_day, action):
    span = 0 if action in ("buy", "refill") else state["history"][-1]["span"]
    info = dict(span=span, day_delta=state["day"] - previous_day,
                end=state["end"], score=state["score"])
    return state, state["score"] or 0, bool(state["end"]), info


def legal_actions(state):
    """Expand the game's compact legal descriptor into executable requests."""
    legal = state["legal"]
    return ([dict(action=a) for a in legal["actions"]]
            + [dict(action="move", target=t) for t in legal["moves"]]
            + [dict(action="buy", item=k, count=n)
               for k, limit in legal["buy"].items() for n in range(1, limit + 1)])
