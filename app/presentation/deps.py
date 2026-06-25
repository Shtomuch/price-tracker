from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, Query

from app.application.protocols import CurrencyConverter, UnitOfWork
from app.domain.money import Currency
from app.infrastructure.bootstrap import build_converter, build_uow


async def get_uow() -> UnitOfWork:
    return build_uow()


async def get_converter() -> CurrencyConverter:
    return build_converter()


async def current_user_id(x_user_id: Annotated[int, Header(alias="X-User-Id")] = 1) -> int:
    return x_user_id


def currency_param(currency: Annotated[str, Query(min_length=3, max_length=3)] = "USD") -> str:
    code = currency.upper()
    Currency(code)  # validates ISO code; raises InvalidCurrencyCodeError -> 422
    return code


UowDep = Annotated[UnitOfWork, Depends(get_uow)]
ConverterDep = Annotated[CurrencyConverter, Depends(get_converter)]
UserIdDep = Annotated[int, Depends(current_user_id)]
CurrencyDep = Annotated[str, Depends(currency_param)]
