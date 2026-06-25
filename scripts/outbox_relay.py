from __future__ import annotations

import argparse
import asyncio
from datetime import UTC, datetime

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.protocols import EmailMessage, EmailSender, UserRepository
from app.infrastructure.bootstrap import build_session, shutdown
from app.infrastructure.email import LoggingEmailSender
from app.infrastructure.models import OutboxMessageRow
from app.infrastructure.repositories import SqlAlchemyUserRepository

logger = structlog.get_logger(__name__)

BATCH_SIZE = 50
POLL_SECONDS = 2.0
MAX_ATTEMPTS = 5


async def _claim(session: AsyncSession, limit: int) -> list[OutboxMessageRow]:
    # FOR UPDATE SKIP LOCKED: concurrent relays never grab the same row.
    # attempts < MAX so a poison message dead-letters instead of head-of-line blocking.
    stmt = (
        select(OutboxMessageRow)
        .where(
            OutboxMessageRow.processed_at.is_(None),
            OutboxMessageRow.attempts < MAX_ATTEMPTS,
        )
        .order_by(OutboxMessageRow.created_at.asc())
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    return list((await session.scalars(stmt)).all())


async def _handle(message: OutboxMessageRow, users: UserRepository, email: EmailSender) -> None:
    if message.type != "AlertTriggered":
        return
    payload = message.payload
    recipient = await users.email_for(int(payload["user_id"]))
    if recipient is None:
        raise ValueError(f"no email for user_id={payload['user_id']}")
    await email.send(
        EmailMessage(
            to=recipient,
            subject="Price drop alert",
            body=(
                f"Product {payload['alert_product_id']} dropped to "
                f"{payload['current_price_usd']} USD "
                f"(threshold {payload['threshold_usd']} USD)."
            ),
        )
    )


async def _process_batch(session: AsyncSession, email: EmailSender, limit: int) -> int:
    users = SqlAlchemyUserRepository(session)
    rows = await _claim(session, limit)
    for message in rows:
        attempts = message.attempts + 1
        try:
            await _handle(message, users, email)
            processed_at: datetime | None = datetime.now(UTC)
        except Exception:
            logger.exception("outbox_handle_failed", id=message.id, attempts=attempts)
            # dead-letter once we hit the cap: stamp processed so it stops re-claiming
            processed_at = datetime.now(UTC) if attempts >= MAX_ATTEMPTS else None
        await session.execute(
            update(OutboxMessageRow)
            .where(OutboxMessageRow.id == message.id)
            .values(processed_at=processed_at, attempts=attempts)
        )
    await session.commit()
    return len(rows)


async def run(*, once: bool, limit: int) -> None:
    email = LoggingEmailSender()
    try:
        while True:
            async with build_session() as session:
                handled = await _process_batch(session, email, limit)
            if once:
                break
            if handled == 0:
                await asyncio.sleep(POLL_SECONDS)
    finally:
        await shutdown()


def main() -> None:
    parser = argparse.ArgumentParser(description="Outbox relay: dispatch pending messages")
    parser.add_argument("--once", action="store_true", help="single pass then exit")
    parser.add_argument("--limit", type=int, default=BATCH_SIZE)
    args = parser.parse_args()
    asyncio.run(run(once=args.once, limit=args.limit))


if __name__ == "__main__":
    main()
