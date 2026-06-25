from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, date, datetime

import structlog

from app.application.protocols import (
    ProductSnapshot,
    StoreProviderRegistry,
    UnitOfWork,
)
from app.domain.entities import PriceDroppedBelowThreshold
from app.domain.money import USD, Money

logger = structlog.get_logger(__name__)

UowFactory = Callable[[], AbstractAsyncContextManager[UnitOfWork]]


class PriceIngestionService:
    def __init__(self, uow_factory: UowFactory, registry: StoreProviderRegistry) -> None:
        self._uow_factory = uow_factory
        self._registry = registry

    async def ingest(self, *, on: date, limit: int) -> None:
        now = datetime.now(UTC)
        async with self._uow_factory() as uow:
            affected = await self._record_prices(uow, on=on, limit=limit)
            for product_id in sorted(affected):
                await self._evaluate_alerts(uow, product_id=product_id, on=on, now=now)
            await uow.commit()
        logger.info("ingestion_done", on=str(on), products=len(affected))

    async def _record_prices(self, uow: UnitOfWork, *, on: date, limit: int) -> set[int]:
        affected: set[int] = set()
        for provider in self._registry.active():
            for snapshot in await provider.fetch_catalog(limit, 0):
                product_id = await self._record_one(uow, provider.store_code, snapshot, on)
                if product_id is not None:
                    affected.add(product_id)
        return affected

    async def _record_one(
        self, uow: UnitOfWork, store_code: str, snapshot: ProductSnapshot, on: date
    ) -> int | None:
        price = Money.of(snapshot.price_usd, USD)
        return await uow.prices.record_price(
            store_code=store_code,
            external_id=snapshot.external_id,
            captured_at=on,
            price_usd=price.amount,
            source="ingest",
        )

    async def _evaluate_alerts(
        self, uow: UnitOfWork, *, product_id: int, on: date, now: datetime
    ) -> None:
        best = await uow.prices.best_today(product_id, on)
        if best is None:
            return
        for subscription in await uow.alerts.active_for_product(product_id):
            event = subscription.evaluate(best, now)  # domain does the comparison + status flip
            if event is None:
                continue
            await uow.alerts.update_status(subscription)
            await self._publish(uow, event, on=on)

    async def _publish(
        self, uow: UnitOfWork, event: PriceDroppedBelowThreshold, *, on: date
    ) -> None:
        await uow.outbox.enqueue(
            "AlertTriggered",
            {
                "aggregate_type": "alert",
                "product_id": event.subscription_id,  # publisher keys aggregate_id on this
                "subscription_id": event.subscription_id,
                "user_id": event.user_id,
                "alert_product_id": event.product_id,
                "threshold_usd": str(event.threshold_usd.amount),
                "current_price_usd": str(event.current_price_usd.amount),
            },
            dedup_key=f"alert-triggered:{event.subscription_id}:{on}",
        )


async def ingest_prices(
    uow_factory: UowFactory,
    registry: StoreProviderRegistry,
    *,
    on: date,
    limit: int,
) -> None:
    await PriceIngestionService(uow_factory, registry).ingest(on=on, limit=limit)
