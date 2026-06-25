from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

import httpx

from app.application.protocols import ProductSnapshot

STORE_CODE = "fakestore"


class FakeStoreProvider:
    def __init__(self, client: httpx.AsyncClient, base_url: str) -> None:
        self._client = client
        self._base_url = base_url.rstrip("/")

    @property
    def store_code(self) -> str:
        return STORE_CODE

    async def fetch_catalog(self, limit: int, skip: int) -> Sequence[ProductSnapshot]:
        resp = await self._client.get(f"{self._base_url}/products")
        resp.raise_for_status()
        items = resp.json()  # bare array
        return [_to_snapshot(item) for item in items[skip : skip + limit]]

    async def fetch_product(self, external_id: str) -> ProductSnapshot | None:
        resp = await self._client.get(f"{self._base_url}/products/{external_id}")
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        item = resp.json()
        return _to_snapshot(item) if item else None


def _to_snapshot(item: dict) -> ProductSnapshot:
    return ProductSnapshot(
        external_id=str(item["id"]),
        name=item.get("title", ""),
        description=item.get("description", ""),
        category=item.get("category", ""),
        price_usd=Decimal(str(item["price"])),
        thumbnail=item.get("image"),
    )
