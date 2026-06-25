from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.protocols import ProductListRow
from app.domain.entities import AlertSubscription, Product, StoreListing
from app.domain.enums import PriceTrend, SortField, SortOrder, SubscriptionStatus
from app.domain.money import USD, Money
from app.domain.pricing import DailyAveragePrice, PricePoint, StorePrice
from app.infrastructure.models import (
    AlertSubscriptionRow,
    DailyProductMetricRow,
    OutboxMessageRow,
    PriceHistoryRow,
    ProductRow,
    StoreProductRow,
    StoreRow,
)


def _usd(amount: Decimal) -> Money:
    return Money.of(amount, USD)


_SORT_COLUMNS = {
    SortField.PRICE: DailyProductMetricRow.price_min_usd,
    SortField.TREND: DailyProductMetricRow.trend,
    SortField.NAME: ProductRow.name,
}


class SqlAlchemyProductRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, product_id: int) -> Product | None:
        row = await self._session.get(ProductRow, product_id)
        if row is None:
            return None
        listings = [
            StoreListing(store_code=sp.store.code, external_id=sp.external_id)
            for sp in row.store_products
        ]
        return Product(
            id=row.id,
            name=row.name,
            description=row.description,
            category=row.category,
            listings=listings,
        )

    async def list_metrics(
        self, sort_by: SortField, order: SortOrder, limit: int, offset: int
    ) -> tuple[list[ProductListRow], int]:
        latest = select(func.max(DailyProductMetricRow.on_date)).scalar_subquery()
        column = _SORT_COLUMNS[sort_by]
        ordering = column.asc() if order is SortOrder.ASC else column.desc()

        stmt = (
            select(
                ProductRow.id,
                ProductRow.name,
                DailyProductMetricRow.price_min_usd,
                DailyProductMetricRow.price_max_usd,
                DailyProductMetricRow.trend,
                DailyProductMetricRow.on_date,
            )
            .join(DailyProductMetricRow, DailyProductMetricRow.product_id == ProductRow.id)
            .where(DailyProductMetricRow.on_date == latest)
            .order_by(ordering, ProductRow.id.asc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        rows = [
            ProductListRow(
                product_id=r.id,
                name=r.name,
                price_min=_usd(r.price_min_usd),
                price_max=_usd(r.price_max_usd),
                trend=PriceTrend(r.trend),
                as_of=r.on_date,
            )
            for r in result.all()
        ]

        total_stmt = (
            select(func.count())
            .select_from(DailyProductMetricRow)
            .where(DailyProductMetricRow.on_date == latest)
        )
        total = await self._session.scalar(total_stmt) or 0
        return rows, total


class SqlAlchemyPriceHistoryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def today_prices(self, product_id: int) -> list[StorePrice]:
        latest = (
            select(func.max(PriceHistoryRow.captured_at))
            .join(StoreProductRow, StoreProductRow.id == PriceHistoryRow.store_product_id)
            .where(StoreProductRow.product_id == product_id)
            .scalar_subquery()
        )
        stmt = (
            select(StoreRow.code, PriceHistoryRow.price_usd)
            .join(StoreProductRow, StoreProductRow.id == PriceHistoryRow.store_product_id)
            .join(StoreRow, StoreRow.id == StoreProductRow.store_id)
            .where(
                StoreProductRow.product_id == product_id,
                PriceHistoryRow.captured_at == latest,
            )
        )
        result = await self._session.execute(stmt)
        return [StorePrice(store_code=code, price=_usd(price)) for code, price in result.all()]

    async def series(
        self, product_id: int, date_from: date, date_to: date, store: str | None
    ) -> list[PricePoint]:
        stmt = (
            select(StoreRow.code, PriceHistoryRow.captured_at, PriceHistoryRow.price_usd)
            .join(StoreProductRow, StoreProductRow.id == PriceHistoryRow.store_product_id)
            .join(StoreRow, StoreRow.id == StoreProductRow.store_id)
            .where(
                StoreProductRow.product_id == product_id,
                PriceHistoryRow.captured_at >= date_from,
                PriceHistoryRow.captured_at <= date_to,
            )
            .order_by(PriceHistoryRow.captured_at.asc())
        )
        if store is not None:
            stmt = stmt.where(StoreRow.code == store)
        result = await self._session.execute(stmt)
        return [
            PricePoint(store_code=code, observed_on=day, price=_usd(price))
            for code, day, price in result.all()
        ]

    async def daily_averages(
        self, product_id: int, date_from: date, date_to: date
    ) -> list[DailyAveragePrice]:
        stmt = (
            select(PriceHistoryRow.captured_at, func.avg(PriceHistoryRow.price_usd))
            .join(StoreProductRow, StoreProductRow.id == PriceHistoryRow.store_product_id)
            .where(
                StoreProductRow.product_id == product_id,
                PriceHistoryRow.captured_at >= date_from,
                PriceHistoryRow.captured_at <= date_to,
            )
            .group_by(PriceHistoryRow.captured_at)
            .order_by(PriceHistoryRow.captured_at.asc())
        )
        result = await self._session.execute(stmt)
        return [
            DailyAveragePrice(on_date=day, average=_usd(Decimal(str(avg))))
            for day, avg in result.all()
        ]


class SqlAlchemyAlertRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def upsert(
        self,
        *,
        user_id: int,
        product_id: int,
        threshold_usd: Money,
        original_amount: Decimal,
        original_currency: str,
    ) -> AlertSubscription:
        existing = await self.find(user_id, product_id, original_currency, original_amount)
        if existing is not None:
            return existing

        row = AlertSubscriptionRow(
            user_id=user_id,
            product_id=product_id,
            threshold_usd=threshold_usd.amount,
            original_amount=original_amount,
            original_currency=original_currency,
            status=SubscriptionStatus.ACTIVE.value,
        )
        self._session.add(row)
        await self._session.flush()
        return _to_alert(row)

    async def find(
        self,
        user_id: int,
        product_id: int,
        original_currency: str,
        original_amount: Decimal,
    ) -> AlertSubscription | None:
        stmt = select(AlertSubscriptionRow).where(
            AlertSubscriptionRow.user_id == user_id,
            AlertSubscriptionRow.product_id == product_id,
            AlertSubscriptionRow.original_currency == original_currency,
            AlertSubscriptionRow.original_amount == original_amount,
        )
        row = await self._session.scalar(stmt)
        return _to_alert(row) if row is not None else None


class SqlAlchemyOutboxPublisher:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def enqueue(self, event_type: str, payload: dict, dedup_key: str | None = None) -> None:
        stmt = pg_insert(OutboxMessageRow).values(
            aggregate_type=payload.get("aggregate_type", "product"),
            aggregate_id=str(payload.get("product_id", "")),
            type=event_type,
            payload=payload,
            dedup_key=dedup_key,
        )
        if dedup_key is not None:
            stmt = stmt.on_conflict_do_nothing(index_elements=[OutboxMessageRow.dedup_key])
        await self._session.execute(stmt)


def _to_alert(row: AlertSubscriptionRow) -> AlertSubscription:
    return AlertSubscription(
        id=row.id,
        user_id=row.user_id,
        product_id=row.product_id,
        threshold_usd=_usd(row.threshold_usd),
        status=SubscriptionStatus(row.status),
        last_triggered_at=row.last_triggered_at,
    )
