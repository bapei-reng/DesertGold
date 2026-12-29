"""Explicit rules used by the planning simulation, not by the game engine."""
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class PlanningRules:
    """Rule parameters shared by route and mining forecasts.

    Defaults reproduce the current game. Weather entries are ordered clear,
    hot, storm. This config does not modify the real game's rules or purchases.
    """
    deadline: int = 35
    pass_days: int = 2
    gold_per_mine: int = 50
    mining_multiplier: int = 2
    food_consumption: Tuple[int, int, int] = (1, 1, 2)
    water_consumption: Tuple[int, int, int] = (1, 3, 1)
    water_with_tent: Tuple[int, int, int] = (1, 1, 1)
    food_weight: int = 10
    water_weight: int = 25
    tent_weight: int = 400
    compass_weight: int = 100
    food_price: int = 10
    water_price: int = 25
    tent_price: int = 400
    compass_price: int = 100
    load_limit: Optional[int] = 1000
    allow_refill: bool = True
    refill_target: int = 25
    base_gold_price: int = 100
    last_full_price_day: int = 29
    daily_price_drop: int = 10
    death_score: int = -10000
    timeout_score: int = 0

    def __post_init__(self):
        positives = (self.deadline, self.pass_days, self.gold_per_mine,
                     self.mining_multiplier, self.food_weight, self.water_weight)
        if any(type(x) is not int or x <= 0 for x in positives):
            raise ValueError('deadline, durations, mine yield, multiplier and supply weights must be positive integers')
        nonnegative = (self.tent_weight, self.compass_weight, self.refill_target,
                       self.base_gold_price, self.last_full_price_day, self.daily_price_drop)
        if any(type(x) is not int or x < 0 for x in nonnegative):
            raise ValueError('weights, refill target and price settings must be nonnegative integers')
        prices = (self.food_price, self.water_price, self.tent_price, self.compass_price)
        if any(type(x) is not int or x <= 0 for x in prices):
            raise ValueError('purchase prices must be positive integers')
        if self.load_limit is not None and (type(self.load_limit) is not int or self.load_limit < 0):
            raise ValueError('load_limit must be a nonnegative integer or None')
        if type(self.allow_refill) is not bool:
            raise ValueError('allow_refill must be boolean')
        if type(self.death_score) is not int or type(self.timeout_score) is not int:
            raise ValueError('terminal scores must be integers')
        for values in (self.food_consumption, self.water_consumption, self.water_with_tent):
            if (not isinstance(values, tuple) or len(values) != 3 or
                    any(type(value) is not int or value < 0 for value in values)):
                raise ValueError('consumption must be a tuple of three nonnegative integers')

    def gold_price(self, day):
        return self.base_gold_price - max(0, day - self.last_full_price_day) * self.daily_price_drop

    @classmethod
    def balanced(cls):
        """Rules of the opt-in balanced game mode (equipment weights and prices)."""
        return cls(tent_weight=140, compass_weight=40,
                   tent_price=150, compass_price=60)
