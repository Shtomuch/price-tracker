from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.domain.enums import SubscriptionStatus
from app.domain.exceptions import InvalidThresholdError
from app.domain.money import Money


@dataclass(frozen=True, slots=True)
class StoreListing:
    store_code: str
    external_id: str


@dataclass(slots=True)
class Product:
    id: int
    name: str
    description: str
    category: str
    listings: list[StoreListing] = field(default_factory=list)

    def is_listed_in(self, store_code: str) -> bool:
        return any(item.store_code == store_code for item in self.listings)

    def external_id(self, store_code: str) -> str | None:
        for listing in self.listings:
            if listing.store_code == store_code:
                return listing.external_id
        return None


@dataclass(frozen=True, slots=True)
class PriceDroppedBelowThreshold:
    subscription_id: int
    user_id: int
    product_id: int
    threshold_usd: Money
    current_price_usd: Money


@dataclass(slots=True)
class AlertSubscription:
    id: int
    user_id: int
    product_id: int
    threshold_usd: Money  # threshold normalized to USD; compared without FX
    status: SubscriptionStatus = SubscriptionStatus.ACTIVE
    last_triggered_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.threshold_usd.amount <= 0:
            raise InvalidThresholdError(f"threshold must be > 0: {self.threshold_usd}")

    def evaluate(
        self, current_best_usd: Money, now: datetime
    ) -> PriceDroppedBelowThreshold | None:
        if self.status is not SubscriptionStatus.ACTIVE:
            return None
        if current_best_usd >= self.threshold_usd:
            return None
        self.status = SubscriptionStatus.TRIGGERED
        self.last_triggered_at = now
        return PriceDroppedBelowThreshold(
            subscription_id=self.id,
            user_id=self.user_id,
            product_id=self.product_id,
            threshold_usd=self.threshold_usd,
            current_price_usd=current_best_usd,
        )

    def rearm(self) -> None:
        # Re-arm once price recovered above threshold, so a later drop fires again.
        if self.status is SubscriptionStatus.TRIGGERED:
            self.status = SubscriptionStatus.ACTIVE

    def cancel(self) -> None:
        self.status = SubscriptionStatus.CANCELLED
