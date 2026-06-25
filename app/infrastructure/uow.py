from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infrastructure.repositories import (
    SqlAlchemyAlertRepository,
    SqlAlchemyOutboxPublisher,
    SqlAlchemyPriceHistoryRepository,
    SqlAlchemyProductRepository,
)


class SqlAlchemyUnitOfWork:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session: AsyncSession | None = None

    async def __aenter__(self) -> SqlAlchemyUnitOfWork:
        self._session = self._session_factory()
        self.products = SqlAlchemyProductRepository(self._session)
        self.prices = SqlAlchemyPriceHistoryRepository(self._session)
        self.alerts = SqlAlchemyAlertRepository(self._session)
        self.outbox = SqlAlchemyOutboxPublisher(self._session)
        return self

    async def __aexit__(self, *exc: object) -> None:
        assert self._session is not None
        try:
            if exc[0] is not None:
                await self.rollback()
        finally:
            await self._session.close()
            self._session = None

    async def commit(self) -> None:
        assert self._session is not None
        await self._session.commit()

    async def rollback(self) -> None:
        assert self._session is not None
        await self._session.rollback()
