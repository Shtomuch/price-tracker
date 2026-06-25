from __future__ import annotations

import contextlib
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from decimal import Decimal

import httpx

from app.domain.exceptions import RateNotAvailableError
from app.domain.exchange import ExchangeRate
from app.domain.money import USD, Currency

_BASE = "USD"


class NbuExchangeRateProvider:
    # NBU publishes UAH per 1 unit of currency. USD->target crosses via UAH:
    # (UAH per USD) / (UAH per target). USD->UAH is the raw USD row.
    def __init__(self, client: httpx.AsyncClient, range_url: str, carry_forward_days: int = 10) -> None:
        self._client = client
        self._range_url = range_url
        self._window = carry_forward_days

    async def rate_on(self, quote: str, on: date) -> ExchangeRate:
        quote = quote.upper()
        if quote == _BASE:
            raise ValueError("rate_on must not be called for USD->USD")

        start = on - timedelta(days=self._window)
        usd_series = await self._uah_per_unit(_BASE, start, on)
        usd_date, usd_rate = _latest_on_or_before(usd_series, on)
        if usd_rate is None:
            raise RateNotAvailableError(_BASE, on)

        if quote == "UAH":
            return ExchangeRate(USD, Currency("UAH"), usd_rate, on, usd_date)

        target_series = await self._uah_per_unit(quote, start, on)
        target_date, target_rate = _latest_on_or_before(target_series, on)
        if target_rate is None or target_rate <= 0:
            raise RateNotAvailableError(quote, on)

        cross = usd_rate / target_rate
        return ExchangeRate(USD, Currency(quote), cross, on, min(usd_date, target_date))

    async def rate_range(
        self, quote: str, date_from: date, date_to: date
    ) -> Mapping[date, ExchangeRate]:
        quote = quote.upper()
        out: dict[date, ExchangeRate] = {}
        if quote == _BASE:
            return out
        day = date_from
        while day <= date_to:
            with contextlib.suppress(RateNotAvailableError):
                out[day] = await self.rate_on(quote, day)
            day += timedelta(days=1)
        return out

    async def _uah_per_unit(self, valcode: str, start: date, end: date) -> dict[date, Decimal]:
        resp = await self._client.get(
            self._range_url,
            params={
                "start": start.strftime("%Y%m%d"),
                "end": end.strftime("%Y%m%d"),
                "valcode": valcode.lower(),
                "json": "",
            },
        )
        resp.raise_for_status()
        series: dict[date, Decimal] = {}
        for row in resp.json():
            d = datetime.strptime(row["exchangedate"], "%d.%m.%Y").date()
            series[d] = Decimal(str(row["rate"]))
        return series


def _latest_on_or_before(series: Mapping[date, Decimal], on: date) -> tuple[date, Decimal | None]:
    candidates = [d for d in series if d <= on]
    if not candidates:
        return on, None
    best = max(candidates)
    return best, series[best]
