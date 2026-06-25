from __future__ import annotations

import argparse
import asyncio
from datetime import date

from app.application.ingestion import ingest_prices
from app.infrastructure.bootstrap import build_registry, build_uow, shutdown

DEFAULT_LIMIT = 30


async def run(*, on: date, limit: int) -> None:
    registry = build_registry()
    try:
        await ingest_prices(build_uow, registry, on=on, limit=limit)
    finally:
        await shutdown()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one price-ingestion pass (cron this daily)")
    parser.add_argument("--on", type=date.fromisoformat, default=date.today())
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    args = parser.parse_args()
    asyncio.run(run(on=args.on, limit=args.limit))


if __name__ == "__main__":
    main()
