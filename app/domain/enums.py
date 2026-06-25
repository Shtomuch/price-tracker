from __future__ import annotations

from enum import Enum


class PriceTrend(Enum):
    DOWN = "DOWN"
    SAME = "SAME"
    UP = "UP"

    @property
    def ordinal(self) -> int:
        return {"DOWN": 0, "SAME": 1, "UP": 2}[self.value]


class SortField(Enum):
    PRICE = "price"
    TREND = "trend"
    NAME = "name"


class SortOrder(Enum):
    ASC = "asc"
    DESC = "desc"


class SubscriptionStatus(Enum):
    ACTIVE = "ACTIVE"
    TRIGGERED = "TRIGGERED"
    CANCELLED = "CANCELLED"
