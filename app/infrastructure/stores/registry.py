from __future__ import annotations

from collections.abc import Sequence

from app.application.protocols import StorePriceProvider
from app.domain.exceptions import StoreNotFoundError


class InMemoryStoreRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, StorePriceProvider] = {}
        self._inactive: set[str] = set()

    def register(self, provider: StorePriceProvider) -> None:
        self._providers[provider.store_code] = provider

    def deactivate(self, store_code: str) -> None:
        self._inactive.add(store_code)

    def get(self, store_code: str) -> StorePriceProvider:
        try:
            return self._providers[store_code]
        except KeyError:
            raise StoreNotFoundError(store_code) from None

    def all(self) -> Sequence[StorePriceProvider]:
        return tuple(self._providers.values())

    def active(self) -> Sequence[StorePriceProvider]:
        return tuple(p for code, p in self._providers.items() if code not in self._inactive)
