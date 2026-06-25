from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.application.protocols import CurrencyConverter, UnitOfWork
from app.domain.enums import SortField, SortOrder
from app.domain.exceptions import DomainError, InvalidThresholdError
from app.domain.money import USD, Currency, Money
from app.domain.services import price_range_today


class ProductNotFoundError(DomainError):
    def __init__(self, product_id: int) -> None:
        self.product_id = product_id
        super().__init__(f"product '{product_id}' not found")


def _currency(code: str) -> Currency:
    return {"USD": USD, "EUR": Currency("EUR"), "UAH": Currency("UAH")}.get(
        code.upper(), Currency(code.upper())
    )


@dataclass(frozen=True, slots=True)
class ListItem:
    product_id: int
    name: str
    price_min: Money
    price_max: Money
    trend: str
    as_of: date


@dataclass(frozen=True, slots=True)
class ProductList:
    items: list[ListItem]
    total: int
    limit: int
    offset: int


@dataclass(frozen=True, slots=True)
class ProductDetail:
    product_id: int
    name: str
    description: str
    price_min: Money
    price_max: Money
    as_of: date


@dataclass(frozen=True, slots=True)
class StorePriceView:
    store: str
    price: Money


@dataclass(frozen=True, slots=True)
class TodayPrices:
    product_id: int
    currency: str
    as_of: date
    prices: list[StorePriceView]


@dataclass(frozen=True, slots=True)
class HistoryPoint:
    on_date: date
    price: Money


@dataclass(frozen=True, slots=True)
class StoreSeries:
    store: str
    points: list[HistoryPoint]


@dataclass(frozen=True, slots=True)
class PriceHistory:
    product_id: int
    currency: str
    date_from: date
    date_to: date
    series: list[StoreSeries]
    average: list[HistoryPoint]


@dataclass(frozen=True, slots=True)
class AlertCreated:
    alert_id: int
    product_id: int
    user_id: int
    threshold_usd: Money
    original_threshold: Money
    original_currency: str
    status: str


async def list_products(
    uow: UnitOfWork,
    converter: CurrencyConverter,
    *,
    currency: str,
    sort_by: SortField,
    order: SortOrder,
    limit: int,
    offset: int,
) -> ProductList:
    async with uow:
        rows, total = await uow.products.list_metrics(sort_by, order, limit, offset)

    today = date.today()
    items: list[ListItem] = []
    for row in rows:
        price_min, price_max = await converter.convert_many(
            [row.price_min, row.price_max], currency, today
        )
        items.append(
            ListItem(
                product_id=row.product_id,
                name=row.name,
                price_min=price_min,
                price_max=price_max,
                trend=row.trend.value,
                as_of=row.as_of,
            )
        )
    return ProductList(items=items, total=total, limit=limit, offset=offset)


async def get_product_detail(
    uow: UnitOfWork,
    converter: CurrencyConverter,
    *,
    product_id: int,
    currency: str,
) -> ProductDetail:
    today = date.today()
    async with uow:
        product = await uow.products.get(product_id)
        if product is None:
            raise ProductNotFoundError(product_id)
        prices = await uow.prices.today_prices(product_id)

    price_range = price_range_today(prices)
    if price_range is None:
        raise ProductNotFoundError(product_id)

    price_min, price_max = await converter.convert_many(
        [price_range.minimum, price_range.maximum], currency, today
    )
    return ProductDetail(
        product_id=product.id,
        name=product.name,
        description=product.description,
        price_min=price_min,
        price_max=price_max,
        as_of=today,
    )


async def get_today_prices(
    uow: UnitOfWork,
    converter: CurrencyConverter,
    *,
    product_id: int,
    currency: str,
) -> TodayPrices:
    today = date.today()
    async with uow:
        product = await uow.products.get(product_id)
        if product is None:
            raise ProductNotFoundError(product_id)
        prices = await uow.prices.today_prices(product_id)

    converted = await converter.convert_many([sp.price for sp in prices], currency, today)
    views = [
        StorePriceView(store=sp.store_code, price=price)
        for sp, price in zip(prices, converted, strict=True)
    ]
    return TodayPrices(product_id=product_id, currency=currency, as_of=today, prices=views)


async def get_price_history(
    uow: UnitOfWork,
    converter: CurrencyConverter,
    *,
    product_id: int,
    currency: str,
    date_from: date,
    date_to: date,
    store: str | None,
) -> PriceHistory:
    async with uow:
        product = await uow.products.get(product_id)
        if product is None:
            raise ProductNotFoundError(product_id)
        points = await uow.prices.series(product_id, date_from, date_to, store)
        averages = await uow.prices.daily_averages(product_id, date_from, date_to)

    by_store: dict[str, list[HistoryPoint]] = {}
    for point in points:
        converted = await converter.convert(point.price, currency, point.observed_on)
        by_store.setdefault(point.store_code, []).append(
            HistoryPoint(on_date=point.observed_on, price=converted)
        )

    series = [
        StoreSeries(store=code, points=sorted(pts, key=lambda p: p.on_date))
        for code, pts in sorted(by_store.items())
    ]

    average: list[HistoryPoint] = []
    for day in sorted(averages, key=lambda d: d.on_date):
        converted = await converter.convert(day.average, currency, day.on_date)
        average.append(HistoryPoint(on_date=day.on_date, price=converted))

    return PriceHistory(
        product_id=product_id,
        currency=currency,
        date_from=date_from,
        date_to=date_to,
        series=series,
        average=average,
    )


async def create_alert(
    uow: UnitOfWork,
    converter: CurrencyConverter,
    *,
    product_id: int,
    user_id: int,
    threshold: Decimal,
    currency: str,
) -> AlertCreated:
    original_currency = currency.upper()
    original = Money.of(threshold, _currency(original_currency))
    threshold_usd = await _to_usd(converter, original, original_currency)

    async with uow:
        product = await uow.products.get(product_id)
        if product is None:
            raise ProductNotFoundError(product_id)
        alert = await uow.alerts.upsert(
            user_id=user_id,
            product_id=product_id,
            threshold_usd=threshold_usd,
            original_amount=threshold,
            original_currency=original_currency,
        )
        # Emit the event in the same transaction as the row (transactional outbox).
        await uow.outbox.enqueue(
            "AlertSubscriptionCreated",
            {
                "aggregate_type": "alert",
                "alert_id": alert.id,
                "product_id": product_id,
                "user_id": user_id,
                "threshold_usd": str(threshold_usd.amount),
                "original_currency": original_currency,
            },
            dedup_key=f"alert-created:{alert.id}",
        )
        await uow.commit()

    return AlertCreated(
        alert_id=alert.id,
        product_id=alert.product_id,
        user_id=alert.user_id,
        threshold_usd=alert.threshold_usd,
        original_threshold=original,
        original_currency=original_currency,
        status=alert.status.value,
    )


async def _to_usd(
    converter: CurrencyConverter, original: Money, original_currency: str
) -> Money:
    # Foreign thresholds are normalized to USD at today's rate. convert() is
    # USD->target, so invert through a 1 USD probe over the same date.
    if original_currency == "USD":
        return Money.of(original.amount, USD)
    today = date.today()
    one_target = await converter.convert(Money.of(Decimal(1), USD), original_currency, today)
    rate = one_target.amount  # target per 1 USD
    if rate <= 0:
        raise DomainError("non-positive FX rate while normalizing threshold")
    result = Money.of(original.amount / rate, USD)
    if result.amount <= 0:
        raise InvalidThresholdError("threshold rounds below 1 cent in USD")
    return result
