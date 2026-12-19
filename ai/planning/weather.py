"""B implements this class. No forecast is fabricated while the model is absent."""


class Weather:
    def reset(self):
        """Clear per-episode evidence and any time index."""

    def predict(self, state: dict, horizon: int = 1) -> list[list[float]]:
        """See ai.contracts.WeatherModel and validate_forecast."""
        raise NotImplementedError("Weather prediction belongs to the planning agent")
