from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/pricetracker"
    db_echo: bool = False
    db_pool_size: int = 10
    db_max_overflow: int = 20

    dummyjson_base_url: str = "https://dummyjson.com"
    fakestore_base_url: str = "https://fakestoreapi.com"

    nbu_range_url: str = "https://bank.gov.ua/NBU_Exchange/exchange_site"
    nbu_current_url: str = "https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange"
    nbu_carry_forward_days: int = 10

    http_timeout_seconds: float = 15.0


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
