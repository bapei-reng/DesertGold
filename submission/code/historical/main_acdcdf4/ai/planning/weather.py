"""Forecast visible weather using the public Markov transition matrix."""


class Weather:
    """Compute each region's marginal weather distribution from observations.

    The complete public history is replayed on each call, so calls are independent
    of their order and repeated queries never count the same evidence twice.
    """

    def reset(self):
        """Start a new episode. No state is retained between predictions."""

    def predict(self, state: dict, horizon: int = 1) -> list[list[float]]:
        """Return NW, NE, SW, SE distributions for state day + horizon.

        Only public-mode observations are supported. Each transition matrix row
        contains integer weights summing to 20, ordered clear, hot, storm.
        """
        if type(horizon) is not int or horizon < 0:
            raise ValueError('horizon must be a nonnegative integer')
        if 'matrix' not in state or 'initial' not in state:
            raise ValueError('weather prediction requires the public matrix and initial weather')
        matrix, initial = state['matrix'], state['initial']
        if (len(matrix) != 3 or any(len(row) != 3 or
                any(type(x) is not int or x < 0 for x in row) or sum(row) != 20
                for row in matrix)):
            raise ValueError('expected a 3x3 integer transition matrix with row sums of 20')
        if len(initial) != 4 or any(type(w) is not int or w not in range(3) for w in initial):
            raise ValueError('expected four initial weather values')
        day = state['day']
        if type(day) is not int or day < 0:
            raise ValueError('day must be a nonnegative integer')

        # Each history record gives the weather at its landing position on the
        # action day, which can differ from the next decision day's weather.
        latest = [(0, w) for w in initial]
        for event in state['history']:
            pos, observed_day, weather = event['pos'], event['day'], event['weather']
            if (type(pos) is not int or not 0 <= pos < 49 or
                    type(observed_day) is not int or not 0 <= observed_day <= day or
                    type(weather) is not int or weather not in range(3)):
                raise ValueError('invalid history weather observation')
            region = 2 * (pos >= 21) + (pos % 7 >= 4)
            if observed_day >= latest[region][0]:
                latest[region] = (observed_day, weather)

        region, weather = state['region'], state['weather']
        if (type(region) is not int or region not in range(4) or
                type(weather) is not int or weather not in range(3)):
            raise ValueError('invalid current weather observation')
        latest[region] = (day, weather)

        forecasts = []
        for observed_day, observed_weather in latest:
            distribution = [float(i == observed_weather) for i in range(3)]
            for _ in range(day + horizon - observed_day):
                distribution = [sum(distribution[i] * matrix[i][j] / 20
                                    for i in range(3)) for j in range(3)]
            forecasts.append(distribution)
        return forecasts
