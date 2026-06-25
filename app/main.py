from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.application.usecases import ProductNotFoundError
from app.domain.exceptions import (
    DomainError,
    InvalidCurrencyCodeError,
    InvalidThresholdError,
    NegativeMoneyError,
    StoreNotFoundError,
)
from app.infrastructure.bootstrap import shutdown
from app.presentation.routers import products
from app.presentation.schemas import ErrorResponse

logger = structlog.get_logger()

_NOT_FOUND = (ProductNotFoundError, StoreNotFoundError)
_UNPROCESSABLE = (InvalidThresholdError, InvalidCurrencyCodeError, NegativeMoneyError)


def _configure_logging() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    )


def _status_for(exc: DomainError) -> int:
    if isinstance(exc, _NOT_FOUND):
        return 404
    if isinstance(exc, _UNPROCESSABLE):
        return 422
    return 400


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    await shutdown()


def create_app() -> FastAPI:
    _configure_logging()
    app = FastAPI(title="Price Tracker", lifespan=_lifespan)
    app.include_router(products.router)

    @app.exception_handler(DomainError)
    async def _domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
        code = _status_for(exc)
        logger.warning("domain_error", error=type(exc).__name__, detail=str(exc), status=code)
        return JSONResponse(
            status_code=code,
            content=ErrorResponse(error=type(exc).__name__, detail=str(exc)).model_dump(),
        )

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
