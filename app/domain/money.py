from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

from app.domain.exceptions import (
    CurrencyMismatchError,
    InvalidCurrencyCodeError,
    NegativeMoneyError,
)

_ISO_4217 = re.compile(r"^[A-Z]{3}$")


@dataclass(frozen=True, slots=True)
class Currency:
    code: str
    minor_units: int = 2

    def __post_init__(self) -> None:
        if not _ISO_4217.match(self.code):
            raise InvalidCurrencyCodeError(self.code)
        if self.minor_units < 0:
            raise ValueError("minor_units must be >= 0")

    def __str__(self) -> str:
        return self.code


USD = Currency("USD")
EUR = Currency("EUR")
UAH = Currency("UAH")


@dataclass(frozen=True, slots=True)
class Money:
    amount: Decimal
    currency: Currency

    @classmethod
    def of(cls, amount: Decimal | str | int, currency: Currency) -> Money:
        # float is forbidden: it is the main source of money rounding bugs.
        if isinstance(amount, float):
            raise TypeError("Money.of() refuses float; pass Decimal or str")
        value = amount if isinstance(amount, Decimal) else Decimal(amount)
        quantum = Decimal(1).scaleb(-currency.minor_units)
        return cls(value.quantize(quantum, rounding=ROUND_HALF_EVEN), currency)

    @classmethod
    def zero(cls, currency: Currency) -> Money:
        return cls.of(0, currency)

    def _guard(self, other: Money) -> None:
        if self.currency != other.currency:
            raise CurrencyMismatchError(self.currency.code, other.currency.code)

    def add(self, other: Money) -> Money:
        self._guard(other)
        return Money(self.amount + other.amount, self.currency)

    def subtract(self, other: Money) -> Money:
        self._guard(other)
        return Money(self.amount - other.amount, self.currency)

    def multiply(self, ratio: Decimal) -> Money:
        return Money.of(self.amount * ratio, self.currency)

    def is_negative(self) -> bool:
        return self.amount < 0

    def require_non_negative(self) -> Money:
        if self.is_negative():
            raise NegativeMoneyError(f"money must be non-negative, got {self}")
        return self

    def __lt__(self, other: Money) -> bool:
        self._guard(other)
        return self.amount < other.amount

    def __le__(self, other: Money) -> bool:
        self._guard(other)
        return self.amount <= other.amount

    def __gt__(self, other: Money) -> bool:
        self._guard(other)
        return self.amount > other.amount

    def __ge__(self, other: Money) -> bool:
        self._guard(other)
        return self.amount >= other.amount

    def __repr__(self) -> str:
        return f"Money({self.amount}, {self.currency.code!r})"

    def __str__(self) -> str:
        return f"{self.amount} {self.currency.code}"
