from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from app.application.protocols import ExchangeRateProvider
from app.domain.money import Money


class FxCurrencyConverter:
    def __init__(self, rates: ExchangeRateProvider) -> None:
        self._rates = rates

    async def convert(self, money_usd: Money, target: str, on: date) -> Money:
        target = target.upper()
        if target == money_usd.currency.code:
            return money_usd
        rate = await self._rates.rate_on(target, on)
        return rate.convert(money_usd)

    async def convert_many(
        self, amounts: Sequence[Money], target: str, on: date
    ) -> Sequence[Money]:
        target = target.upper()
        if not amounts:
            return []
        if target == amounts[0].currency.code:
            return list(amounts)
        rate = await self._rates.rate_on(target, on)
        return [rate.convert(m) for m in amounts]
