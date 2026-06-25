from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Query, status

from app.application import usecases
from app.domain.enums import SortField, SortOrder
from app.presentation.deps import ConverterDep, CurrencyDep, UowDep, UserIdDep
from app.presentation.schemas import (
    AlertResponse,
    CreateAlertRequest,
    HistoryPointItem,
    PriceHistoryResponse,
    ProductDetailResponse,
    ProductListItem,
    ProductListResponse,
    StorePriceItem,
    StorePricesResponse,
    StoreSeriesItem,
)

router = APIRouter(prefix="/products", tags=["products"])


@router.get("", response_model=ProductListResponse)
async def list_products(
    uow: UowDep,
    converter: ConverterDep,
    currency: CurrencyDep,
    sort_by: SortField = SortField.PRICE,
    order: SortOrder = SortOrder.ASC,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> ProductListResponse:
    result = await usecases.list_products(
        uow, converter, currency=currency, sort_by=sort_by, order=order, limit=limit, offset=offset
    )
    return ProductListResponse(
        items=[
            ProductListItem(
                product_id=item.product_id,
                name=item.name,
                price_min=item.price_min.amount,
                price_max=item.price_max.amount,
                currency=str(item.price_min.currency),
                trend=item.trend,
                as_of=item.as_of,
            )
            for item in result.items
        ],
        total=result.total,
        limit=result.limit,
        offset=result.offset,
    )


@router.get("/{product_id}", response_model=ProductDetailResponse)
async def get_product(
    product_id: int,
    uow: UowDep,
    converter: ConverterDep,
    currency: CurrencyDep,
) -> ProductDetailResponse:
    result = await usecases.get_product_detail(
        uow, converter, product_id=product_id, currency=currency
    )
    return ProductDetailResponse(
        product_id=result.product_id,
        name=result.name,
        description=result.description,
        price_min=result.price_min.amount,
        price_max=result.price_max.amount,
        currency=str(result.price_min.currency),
        as_of=result.as_of,
    )


@router.get("/{product_id}/prices", response_model=StorePricesResponse)
async def get_product_prices(
    product_id: int,
    uow: UowDep,
    converter: ConverterDep,
    currency: CurrencyDep,
) -> StorePricesResponse:
    result = await usecases.get_today_prices(
        uow, converter, product_id=product_id, currency=currency
    )
    return StorePricesResponse(
        product_id=result.product_id,
        currency=result.currency,
        as_of=result.as_of,
        prices=[StorePriceItem(store=p.store, price=p.price.amount) for p in result.prices],
    )


@router.get("/{product_id}/history", response_model=PriceHistoryResponse)
async def get_product_history(
    product_id: int,
    uow: UowDep,
    converter: ConverterDep,
    currency: CurrencyDep,
    date_from: date,
    date_to: date,
    store: str | None = None,
) -> PriceHistoryResponse:
    result = await usecases.get_price_history(
        uow,
        converter,
        product_id=product_id,
        currency=currency,
        date_from=date_from,
        date_to=date_to,
        store=store,
    )
    return PriceHistoryResponse(
        product_id=result.product_id,
        currency=result.currency,
        date_from=result.date_from,
        date_to=result.date_to,
        series=[
            StoreSeriesItem(
                store=s.store,
                points=[HistoryPointItem(date=pt.on_date, price=pt.price.amount) for pt in s.points],
            )
            for s in result.series
        ],
        average=[HistoryPointItem(date=pt.on_date, price=pt.price.amount) for pt in result.average],
    )


@router.post("/{product_id}/alerts", response_model=AlertResponse, status_code=status.HTTP_201_CREATED)
async def create_alert(
    product_id: int,
    body: CreateAlertRequest,
    uow: UowDep,
    converter: ConverterDep,
    user_id: UserIdDep,
) -> AlertResponse:
    result = await usecases.create_alert(
        uow,
        converter,
        product_id=product_id,
        user_id=user_id,
        threshold=body.threshold,
        currency=body.currency,
    )
    return AlertResponse(
        alert_id=result.alert_id,
        product_id=result.product_id,
        user_id=result.user_id,
        threshold_usd=result.threshold_usd.amount,
        original_threshold=result.original_threshold.amount,
        original_currency=result.original_currency,
        status=result.status,
    )
