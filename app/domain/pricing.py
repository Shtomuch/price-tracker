from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from app.domain.exceptions import EmptyPriceSetError, NegativeMoneyError
from app.domain.money import Currency, Money


@dataclass(frozen=True, slots=True)
class StorePrice:
    store_code: str
    price: Money

    def __post_init__(self) -> None:
        if self.price.is_negative():
            raise NegativeMoneyError(f"store price negative: {self.price}")


@dataclass(frozen=True, slots=True)
class PriceRange:
    minimum: Money
    maximum: Money

    @property
    def currency(self) -> Currency:
        return self.minimum.currency

    @classmethod
    def of(cls, prices: list[Money]) -> PriceRange:
        if not prices:
            raise EmptyPriceSetError("cannot build range from empty prices")
        return cls(min(prices), max(prices))


@dataclass(frozen=True, slots=True)
class PricePoint:
    store_code: str
    observed_on: date
    price: Money


@dataclass(frozen=True, slots=True)
class DailyAveragePrice:
    on_date: date
    average: Money
