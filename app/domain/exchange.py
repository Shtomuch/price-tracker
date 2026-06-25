from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.domain.exceptions import CurrencyMismatchError, InvalidExchangeRateError
from app.domain.money import Currency, Money


@dataclass(frozen=True, slots=True)
class ExchangeRate:
    # rate units of quote per 1 unit of base.
    # effective_date may be earlier than requested_for (carry-forward over
    # weekends/holidays when NBU publishes nothing).
    base: Currency
    quote: Currency
    rate: Decimal
    requested_for: date
    effective_date: date

    def __post_init__(self) -> None:
        if self.rate <= 0:
            raise InvalidExchangeRateError(f"rate must be > 0, got {self.rate}")
        if self.base == self.quote:
            raise InvalidExchangeRateError(f"base == quote: {self.base.code}")
        if self.effective_date > self.requested_for:
            raise InvalidExchangeRateError("effective_date after requested_for")

    def convert(self, money: Money) -> Money:
        if money.currency != self.base:
            raise CurrencyMismatchError(money.currency.code, self.base.code)
        return Money.of(money.amount * self.rate, self.quote)
