from __future__ import annotations

import structlog

from app.application.protocols import EmailMessage

logger = structlog.get_logger(__name__)


class LoggingEmailSender:
    # Default transport for non-prod/tests. An SMTP/provider adapter swaps in
    # here without touching callers; the EmailSender contract holds.
    async def send(self, message: EmailMessage) -> None:
        logger.info("email_sent", to=message.to, subject=message.subject, body=message.body)
