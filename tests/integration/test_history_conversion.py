from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.application.usecases import get_price_history
from app.domain.exchange import ExchangeRate
from app.domain.money import USD, Currency, Money
from app.domain.pricing import DailyAveragePrice, PricePoint


class _FakeConverter:
    # Per-date rate: each day converts with ITS OWN rate, proving historical FX
    # is not done with today's rate.
    def __init__(self, rates: dict[date, Decimal]) -> None:
        self._rates = rates

    async def convert(self, money_usd: Money, target: str, on: date) -> Money:
        rate = ExchangeRate(USD, Currency(target), self._rates[on], on, on)
        return rate.convert(money_usd)

    async def convert_many(self, amounts, target, on):
        return [await self.convert(m, target, on) for m in amounts]


class _FakePrices:
    def __init__(self, points, averages) -> None:
        self._points, self._averages = points, averages

    async def series(self, product_id, date_from, date_to, store):
        return self._points

    async def daily_averages(self, product_id, date_from, date_to):
        return self._averages

    async def today_prices(self, product_id):
        return []


class _FakeProducts:
    async def get(self, product_id):
        return object()


class _FakeUow:
    def __init__(self, prices) -> None:
        self.prices = prices
        self.products = _FakeProducts()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return None


@pytest.mark.asyncio
async def test_history_uses_per_date_rate():
    d1, d2 = date(2024, 1, 1), date(2024, 1, 2)
    points = [
        PricePoint("dummyjson", d1, Money.of("10", USD)),
        PricePoint("dummyjson", d2, Money.of("10", USD)),
    ]
    averages = [DailyAveragePrice(d1, Money.of("10", USD)), DailyAveragePrice(d2, Money.of("10", USD))]
    converter = _FakeConverter({d1: Decimal("38"), d2: Decimal("40")})
    uow = _FakeUow(_FakePrices(points, averages))

    result = await get_price_history(
        uow, converter, product_id=1, currency="UAH", date_from=d1, date_to=d2, store=None
    )
    pts = result.series[0].points
    # same 10 USD converts to 380 on d1 and 400 on d2 -> own-date rate applied
    assert pts[0].price.amount == Decimal("380.00")
    assert pts[1].price.amount == Decimal("400.00")
