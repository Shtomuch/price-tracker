from __future__ import annotations

import httpx

from app.infrastructure.config import Settings, get_settings
from app.infrastructure.db import create_engine, create_sessionmaker
from app.infrastructure.fx.converter import FxCurrencyConverter
from app.infrastructure.fx.nbu import NbuExchangeRateProvider
from app.infrastructure.stores.dummyjson import DummyJsonProvider
from app.infrastructure.stores.fakestore import FakeStoreProvider
from app.infrastructure.stores.registry import InMemoryStoreRegistry
from app.infrastructure.uow import SqlAlchemyUnitOfWork

_settings: Settings = get_settings()
_engine = create_engine(_settings)
_sessionmaker = create_sessionmaker(_engine)
_http = httpx.AsyncClient(timeout=_settings.http_timeout_seconds)


def build_uow() -> SqlAlchemyUnitOfWork:
    # Fresh instance per call so concurrent requests never share a session.
    return SqlAlchemyUnitOfWork(_sessionmaker)


def build_session():
    return _sessionmaker()


def build_converter() -> FxCurrencyConverter:
    provider = NbuExchangeRateProvider(
        _http, _settings.nbu_range_url, _settings.nbu_carry_forward_days
    )
    return FxCurrencyConverter(provider)


def build_registry() -> InMemoryStoreRegistry:
    registry = InMemoryStoreRegistry()
    registry.register(DummyJsonProvider(_http, _settings.dummyjson_base_url))
    registry.register(FakeStoreProvider(_http, _settings.fakestore_base_url))
    return registry


async def shutdown() -> None:
    await _http.aclose()
    await _engine.dispose()
