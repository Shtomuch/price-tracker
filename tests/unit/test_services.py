from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.domain.enums import PriceTrend
from app.domain.money import USD, Money
from app.domain.pricing import DailyAveragePrice, StorePrice
from app.domain.services import (
    calculate_trend,
    daily_average,
    price_range_today,
    trend_baseline,
)


def _hist(value: str, days: int = 30) -> list[DailyAveragePrice]:
    return [DailyAveragePrice(date(2024, 1, i + 1), Money.of(value, USD)) for i in range(days)]


def test_range_empty_is_none():
    assert price_range_today([]) is None


def test_range_min_max():
    pr = price_range_today(
        [StorePrice("a", Money.of("8", USD)), StorePrice("b", Money.of("5", USD))]
    )
    assert pr.minimum.amount == Decimal("5.00")
    assert pr.maximum.amount == Decimal("8.00")


def test_daily_average_rounds_once():
    avg = daily_average([Money.of("10", USD), Money.of("11", USD)], USD)
    assert avg.amount == Decimal("10.50")


def test_baseline_none_when_empty():
    assert trend_baseline([], USD) is None


@pytest.mark.parametrize(
    "today,expected",
    [
        ("8", PriceTrend.DOWN),
        ("10", PriceTrend.SAME),
        ("10.05", PriceTrend.SAME),  # within 1% band
        ("12", PriceTrend.UP),
    ],
)
def test_trend_classification(today, expected):
    assert calculate_trend(Money.of(today, USD), _hist("10")) is expected


def test_trend_same_without_history():
    assert calculate_trend(Money.of("8", USD), []) is PriceTrend.SAME
