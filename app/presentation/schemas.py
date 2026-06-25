from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    error: str
    detail: str


class ProductListItem(BaseModel):
    product_id: int
    name: str
    price_min: Decimal
    price_max: Decimal
    currency: str
    trend: str
    as_of: date


class ProductListResponse(BaseModel):
    items: list[ProductListItem]
    total: int
    limit: int
    offset: int


class ProductDetailResponse(BaseModel):
    product_id: int
    name: str
    description: str
    price_min: Decimal
    price_max: Decimal
    currency: str
    as_of: date


class StorePriceItem(BaseModel):
    store: str
    price: Decimal


class StorePricesResponse(BaseModel):
    product_id: int
    currency: str
    as_of: date
    prices: list[StorePriceItem]


class HistoryPointItem(BaseModel):
    date: date
    price: Decimal


class StoreSeriesItem(BaseModel):
    store: str
    points: list[HistoryPointItem]


class PriceHistoryResponse(BaseModel):
    product_id: int
    currency: str
    date_from: date
    date_to: date
    series: list[StoreSeriesItem]
    average: list[HistoryPointItem]


class CreateAlertRequest(BaseModel):
    threshold: Decimal = Field(gt=0)
    currency: str = "USD"


class AlertResponse(BaseModel):
    alert_id: int
    product_id: int
    user_id: int
    threshold_usd: Decimal
    original_threshold: Decimal
    original_currency: str
    status: str
