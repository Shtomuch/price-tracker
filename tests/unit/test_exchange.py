from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.domain.exceptions import CurrencyMismatchError, InvalidExchangeRateError
from app.domain.exchange import ExchangeRate
from app.domain.money import EUR, UAH, USD, Money


def test_convert_usd_to_eur():
    r = ExchangeRate(USD, EUR, Decimal("0.92"), date(2024, 1, 3), date(2024, 1, 3))
    assert r.convert(Money.of("10", USD)).amount == Decimal("9.20")


def test_convert_wrong_base():
    r = ExchangeRate(USD, EUR, Decimal("0.92"), date(2024, 1, 3), date(2024, 1, 3))
    with pytest.raises(CurrencyMismatchError):
        r.convert(Money.of("10", EUR))


def test_rejects_non_positive_rate():
    with pytest.raises(InvalidExchangeRateError):
        ExchangeRate(USD, UAH, Decimal("0"), date(2024, 1, 3), date(2024, 1, 3))


def test_rejects_same_base_quote():
    with pytest.raises(InvalidExchangeRateError):
        ExchangeRate(USD, USD, Decimal("1"), date(2024, 1, 3), date(2024, 1, 3))


def test_carry_forward_effective_before_requested():
    # weekend price asks for the 6th, rate effective on the 5th -> allowed
    r = ExchangeRate(USD, UAH, Decimal("38"), date(2024, 1, 6), date(2024, 1, 5))
    assert r.effective_date < r.requested_for


def test_effective_after_requested_rejected():
    with pytest.raises(InvalidExchangeRateError):
        ExchangeRate(USD, UAH, Decimal("38"), date(2024, 1, 5), date(2024, 1, 6))
