from __future__ import annotations

import asyncio
import random
from datetime import date, timedelta
from decimal import Decimal

import httpx
from sqlalchemy import delete, select

from app.domain.money import USD, Money
from app.domain.pricing import DailyAveragePrice, StorePrice
from app.domain.services import calculate_trend, daily_average, price_range_today
from app.infrastructure.config import get_settings
from app.infrastructure.db import create_engine, create_sessionmaker
from app.infrastructure.models import (
    DailyProductMetricRow,
    PriceHistoryRow,
    ProductRow,
    StoreProductRow,
    StoreRow,
    UserRow,
)
from app.infrastructure.stores.dummyjson import DummyJsonProvider
from app.infrastructure.stores.fakestore import FakeStoreProvider

HISTORY_DAYS = 40
PRODUCTS_PER_STORE = 15
_RNG = random.Random(42)


async def main() -> None:
    settings = get_settings()
    engine = create_engine(settings)
    sessionmaker = create_sessionmaker(engine)

    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as http:
        providers = [
            ("dummyjson", "DummyJSON", DummyJsonProvider(http, settings.dummyjson_base_url)),
            ("fakestore", "Fake Store", FakeStoreProvider(http, settings.fakestore_base_url)),
        ]
        catalogs = {
            code: await provider.fetch_catalog(PRODUCTS_PER_STORE, 0)
            for code, _, provider in providers
        }

    async with sessionmaker() as session:
        await _clear(session)
        await _seed_users(session)
        store_ids = await _seed_stores(session, providers)
        sp_map = await _seed_products(session, catalogs, store_ids)
        await session.flush()
        await _seed_history(session, sp_map)
        await _seed_metrics(session, sp_map)
        await session.commit()

    await engine.dispose()
    print("seed done")


async def _clear(session) -> None:
    for model in (
        DailyProductMetricRow,
        PriceHistoryRow,
        StoreProductRow,
        ProductRow,
        StoreRow,
        UserRow,
    ):
        await session.execute(delete(model))


async def _seed_users(session) -> None:
    for uid, email in ((1, "user1@example.com"), (7, "denys@example.com")):
        session.add(UserRow(id=uid, email=email))
    await session.flush()


async def _seed_stores(session, providers) -> dict[str, int]:
    ids: dict[str, int] = {}
    for code, name, _ in providers:
        row = StoreRow(code=code, name=name, adapter_key=code, base_url="")
        session.add(row)
        await session.flush()
        ids[code] = row.id
    return ids


async def _seed_products(session, catalogs, store_ids) -> dict[int, list[int]]:
    # Returns product_id -> list of store_product ids carrying it.
    sp_map: dict[int, list[int]] = {}
    for store_code, snapshots in catalogs.items():
        for snap in snapshots:
            product = ProductRow(
                name=snap.name,
                description=snap.description,
                category=snap.category,
                thumbnail_url=snap.thumbnail,
            )
            session.add(product)
            await session.flush()
            sp = StoreProductRow(
                product_id=product.id,
                store_id=store_ids[store_code],
                external_id=snap.external_id,
            )
            session.add(sp)
            await session.flush()
            sp_map[product.id] = [sp.id]
            # Half the products are also carried by another store, to exercise
            # multi-store ranges. Pick from the actual store set, not a hardcoded pair.
            others = [c for c in store_ids if c != store_code]
            if others and _RNG.random() < 0.5:
                other = _RNG.choice(others)
                sp2 = StoreProductRow(
                    product_id=product.id,
                    store_id=store_ids[other],
                    external_id=f"x{snap.external_id}",
                )
                session.add(sp2)
                await session.flush()
                sp_map[product.id].append(sp2.id)
            _base_price[product.id] = Decimal(str(snap.price_usd))
    return sp_map


_base_price: dict[int, Decimal] = {}


async def _seed_history(session, sp_map) -> None:
    today = date.today()
    for product_id, sp_ids in sp_map.items():
        base = _base_price.get(product_id, Decimal("50"))
        for offset in range(HISTORY_DAYS):
            day = today - timedelta(days=HISTORY_DAYS - 1 - offset)
            for sp_id in sp_ids:
                jitter = Decimal(str(_RNG.uniform(-0.15, 0.15)))
                drift = Decimal(str((offset - HISTORY_DAYS) * 0.002))
                price = (base * (Decimal(1) + jitter + drift)).quantize(Decimal("0.01"))
                if price <= 0:
                    price = Decimal("0.01")
                session.add(
                    PriceHistoryRow(
                        store_product_id=sp_id,
                        captured_at=day,
                        price_usd=price,
                        source="seed",
                    )
                )


async def _seed_metrics(session, sp_map) -> None:
    today = date.today()
    window_start = today - timedelta(days=30)
    for product_id in sp_map:
        prices_by_day = await _prices_by_day(session, product_id, window_start, today)
        today_prices = prices_by_day.get(today, [])
        if not today_prices:
            continue
        store_prices = [StorePrice(store_code="x", price=Money.of(p, USD)) for p in today_prices]
        rng = price_range_today(store_prices)
        today_avg = daily_average([sp.price for sp in store_prices], USD)

        prev = [
            DailyAveragePrice(d, daily_average([Money.of(p, USD) for p in prices], USD))
            for d, prices in sorted(prices_by_day.items())
            if window_start <= d < today and prices
        ]
        trend = calculate_trend(today_avg, prev)
        baseline = None
        if prev:
            total = sum((d.average.amount for d in prev), start=Decimal(0))
            baseline = (total / len(prev)).quantize(Decimal("0.01"))

        session.add(
            DailyProductMetricRow(
                product_id=product_id,
                on_date=today,
                today_avg_usd=today_avg.amount,
                price_min_usd=rng.minimum.amount,
                price_max_usd=rng.maximum.amount,
                prev_30d_avg_usd=baseline,
                trend=trend.value,
            )
        )


async def _prices_by_day(session, product_id, date_from, date_to) -> dict[date, list[Decimal]]:
    stmt = (
        select(PriceHistoryRow.captured_at, PriceHistoryRow.price_usd)
        .join(StoreProductRow, StoreProductRow.id == PriceHistoryRow.store_product_id)
        .where(
            StoreProductRow.product_id == product_id,
            PriceHistoryRow.captured_at >= date_from,
            PriceHistoryRow.captured_at <= date_to,
        )
    )
    out: dict[date, list[Decimal]] = {}
    for day, price in (await session.execute(stmt)).all():
        out.setdefault(day, []).append(price)
    return out


if __name__ == "__main__":
    asyncio.run(main())
