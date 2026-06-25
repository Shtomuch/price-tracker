from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol, runtime_checkable

from app.domain.entities import AlertSubscription, Product
from app.domain.enums import PriceTrend, SortField, SortOrder
from app.domain.exchange import ExchangeRate
from app.domain.money import Money
from app.domain.pricing import DailyAveragePrice, PricePoint, StorePrice


@dataclass(frozen=True, slots=True)
class ProductSnapshot:
    external_id: str
    name: str
    description: str
    category: str
    price_usd: Decimal
    thumbnail: str | None = None


@dataclass(frozen=True, slots=True)
class ProductListRow:
    product_id: int
    name: str
    price_min: Money  # USD
    price_max: Money  # USD
    trend: PriceTrend
    as_of: date


@runtime_checkable
class StorePriceProvider(Protocol):
    @property
    def store_code(self) -> str: ...

    async def fetch_catalog(self, limit: int, skip: int) -> Sequence[ProductSnapshot]: ...

    async def fetch_product(self, external_id: str) -> ProductSnapshot | None: ...


class StoreProviderRegistry(Protocol):
    def register(self, provider: StorePriceProvider) -> None: ...

    def get(self, store_code: str) -> StorePriceProvider: ...

    def all(self) -> Sequence[StorePriceProvider]: ...

    def active(self) -> Sequence[StorePriceProvider]: ...


class ExchangeRateProvider(Protocol):
    # base is always USD; carry-forward to the last rate on-or-before `on`.
    async def rate_on(self, quote: str, on: date) -> ExchangeRate: ...

    async def rate_range(
        self, quote: str, date_from: date, date_to: date
    ) -> Mapping[date, ExchangeRate]: ...


class CurrencyConverter(Protocol):
    async def convert(self, money_usd: Money, target: str, on: date) -> Money: ...

    async def convert_many(
        self, amounts: Sequence[Money], target: str, on: date
    ) -> Sequence[Money]: ...


class ProductRepository(Protocol):
    async def get(self, product_id: int) -> Product | None: ...

    async def list_metrics(
        self, sort_by: SortField, order: SortOrder, limit: int, offset: int
    ) -> tuple[list[ProductListRow], int]: ...


class PriceHistoryRepository(Protocol):
    async def today_prices(self, product_id: int) -> list[StorePrice]: ...

    async def series(
        self, product_id: int, date_from: date, date_to: date, store: str | None
    ) -> list[PricePoint]: ...

    async def daily_averages(
        self, product_id: int, date_from: date, date_to: date
    ) -> list[DailyAveragePrice]: ...

    async def record_price(
        self, store_code: str, external_id: str, captured_at: date, price_usd: Decimal, source: str
    ) -> int | None: ...

    async def best_today(self, product_id: int, on: date) -> Money | None: ...


class AlertRepository(Protocol):
    async def upsert(
        self,
        *,
        user_id: int,
        product_id: int,
        threshold_usd: Money,
        original_amount: Decimal,
        original_currency: str,
    ) -> AlertSubscription: ...

    async def find(
        self,
        user_id: int,
        product_id: int,
        original_currency: str,
        original_amount: Decimal,
    ) -> AlertSubscription | None: ...

    async def active_for_product(self, product_id: int) -> list[AlertSubscription]: ...

    async def update_status(self, subscription: AlertSubscription) -> None: ...


class OutboxPublisher(Protocol):
    async def enqueue(
        self, event_type: str, payload: dict, dedup_key: str | None = None
    ) -> None: ...


class UnitOfWork(Protocol):
    products: ProductRepository
    prices: PriceHistoryRepository
    alerts: AlertRepository
    outbox: OutboxPublisher

    async def __aenter__(self) -> UnitOfWork: ...

    async def __aexit__(self, *exc: object) -> None: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...


@dataclass(frozen=True, slots=True)
class EmailMessage:
    to: str
    subject: str
    body: str


class EmailSender(Protocol):
    async def send(self, message: EmailMessage) -> None: ...


class UserRepository(Protocol):
    async def email_for(self, user_id: int) -> str | None: ...
