from __future__ import annotations

from decimal import Decimal

from app.domain.enums import PriceTrend, SortField
from app.domain.exceptions import EmptyPriceSetError
from app.domain.money import Currency, Money
from app.domain.pricing import DailyAveragePrice, PriceRange, StorePrice

DEFAULT_TREND_TOLERANCE = Decimal("0.01")  # 1% band around the 30d baseline


def price_range_today(prices: list[StorePrice]) -> PriceRange | None:
    if not prices:
        return None
    return PriceRange.of([sp.price for sp in prices])


def daily_average(prices: list[Money], currency: Currency) -> Money:
    if not prices:
        raise EmptyPriceSetError("daily average over empty set")
    total = sum((p.amount for p in prices), start=Decimal(0))
    return Money.of(total / len(prices), currency)


def trend_baseline(previous_30d: list[DailyAveragePrice], currency: Currency) -> Money | None:
    # Average the daily averages, rounding ONCE at the end to avoid bias near
    # the tolerance band. Missing days are absent, never zero-filled.
    if not previous_30d:
        return None
    total = sum((d.average.amount for d in previous_30d), start=Decimal(0))
    return Money.of(total / len(previous_30d), currency)


def calculate_trend(
    today: Money,
    previous_30d: list[DailyAveragePrice],
    tolerance: Decimal = DEFAULT_TREND_TOLERANCE,
) -> PriceTrend:
    baseline = trend_baseline(previous_30d, today.currency)
    if baseline is None:
        return PriceTrend.SAME
    delta = baseline.amount * tolerance
    if today.amount < baseline.amount - delta:
        return PriceTrend.DOWN
    if today.amount > baseline.amount + delta:
        return PriceTrend.UP
    return PriceTrend.SAME


def sort_key(field: SortField):
    if field is SortField.PRICE:
        return lambda row: (row.price_min.amount, row.name.casefold())
    if field is SortField.TREND:
        return lambda row: (row.trend.ordinal, row.name.casefold())
    return lambda row: row.name.casefold()
