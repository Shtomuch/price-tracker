from __future__ import annotations

from datetime import datetime

import pytest

from app.domain.entities import AlertSubscription, Product, StoreListing
from app.domain.enums import SubscriptionStatus
from app.domain.exceptions import InvalidThresholdError
from app.domain.money import USD, Money

_NOW = datetime(2024, 1, 1)


def test_product_listing_lookup():
    p = Product(1, "x", "d", "c", [StoreListing("dummyjson", "42")])
    assert p.is_listed_in("dummyjson")
    assert p.external_id("dummyjson") == "42"
    assert p.external_id("fakestore") is None


def test_threshold_must_be_positive():
    with pytest.raises(InvalidThresholdError):
        AlertSubscription(1, 1, 1, Money.of("0", USD))


def test_alert_fires_below_threshold():
    sub = AlertSubscription(1, 7, 3, Money.of("10", USD))
    ev = sub.evaluate(Money.of("8", USD), _NOW)
    assert ev is not None
    assert ev.current_price_usd.amount == Money.of("8", USD).amount
    assert sub.status is SubscriptionStatus.TRIGGERED


def test_alert_silent_at_or_above_threshold():
    sub = AlertSubscription(1, 7, 3, Money.of("10", USD))
    assert sub.evaluate(Money.of("10", USD), _NOW) is None
    assert sub.status is SubscriptionStatus.ACTIVE


def test_alert_does_not_refire_until_rearmed():
    sub = AlertSubscription(1, 7, 3, Money.of("10", USD))
    sub.evaluate(Money.of("8", USD), _NOW)
    assert sub.evaluate(Money.of("7", USD), _NOW) is None
    sub.rearm()
    assert sub.evaluate(Money.of("7", USD), _NOW) is not None
