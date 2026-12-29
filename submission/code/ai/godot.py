"""Optional live adapter. Only reset() starts a game and replaces the shared save."""

from client import Expedition

from .contracts import step_result


class GodotEnv:
    """Own one live connection. Do not interleave manual or other client actions."""

    def __init__(self, client=None):
        self.client = client if client is not None else Expedition()

    def get_observation(self):
        return self.client.act("state")

    def get_legal_actions(self):
        return self.get_observation()["legal"]

    def get_score(self):
        return self.get_observation()["score"]

    def reset(self, seed=None, open=False, *, rules="classic"):
        params = {} if seed is None else dict(seed=seed)
        if rules != "classic":
            params["rules"] = rules
        return self.client.act("reset", open=open, **params)

    def step(self, action):
        if not isinstance(action, dict) or action.get("action") not in (
            "buy", "begin", "move", "stay", "mine", "refill", "settle"
        ):
            raise ValueError("Expected a game action; reset must be explicit")
        day = self.get_observation()["day"]
        return step_result(self.client.act(**action), day, action["action"])

    def close(self):
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
