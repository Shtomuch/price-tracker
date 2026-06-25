from __future__ import annotations

from decimal import Decimal

import pytest

from app.domain.exceptions import CurrencyMismatchError, NegativeMoneyError
from app.domain.money import EUR, USD, Money


def test_rejects_float():
    with pytest.raises(TypeError):
        Money.of(1.5, USD)


def test_quantizes_to_minor_units():
    assert Money.of("9.999", USD).amount == Decimal("10.00")
    assert Money.of("9.994", USD).amount == Decimal("9.99")


def test_arithmetic_same_currency():
    assert Money.of("5", USD).add(Money.of("3", USD)).amount == Decimal("8.00")
    assert Money.of("5", USD).subtract(Money.of("3", USD)).amount == Decimal("2.00")


def test_arithmetic_currency_guard():
    with pytest.raises(CurrencyMismatchError):
        Money.of("5", USD).add(Money.of("3", EUR))


def test_compare_currency_guard():
    with pytest.raises(CurrencyMismatchError):
        _ = Money.of("5", USD) < Money.of("3", EUR)


def test_multiply_ratio():
    assert Money.of("10", USD).multiply(Decimal("0.92")).amount == Decimal("9.20")


def test_non_negative_guard():
    with pytest.raises(NegativeMoneyError):
        Money.of("-1", USD).require_non_negative()


def test_ordering():
    assert Money.of("3", USD) < Money.of("5", USD)
    assert min(Money.of("3", USD), Money.of("5", USD)).amount == Decimal("3.00")
