from __future__ import annotations


class DomainError(Exception):
    pass


class CurrencyMismatchError(DomainError):
    def __init__(self, left: str, right: str) -> None:
        self.left, self.right = left, right
        super().__init__(f"currency mismatch: {left} vs {right}")


class NegativeMoneyError(DomainError):
    pass


class InvalidCurrencyCodeError(DomainError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(f"invalid currency code: {code!r}")


class InvalidExchangeRateError(DomainError):
    pass


class RateNotAvailableError(DomainError):
    def __init__(self, currency: str, on: object) -> None:
        self.currency, self.on = currency, on
        super().__init__(f"no exchange rate for {currency} on or before {on}")


class EmptyPriceSetError(DomainError):
    pass


class StoreNotFoundError(DomainError):
    def __init__(self, store_code: str) -> None:
        self.store_code = store_code
        super().__init__(f"no provider registered for store {store_code!r}")


class InvalidThresholdError(DomainError):
    pass
