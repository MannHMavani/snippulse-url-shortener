"""Pluggable password-reset notification dispatcher with test/dev outbox."""

import asyncio
import smtplib
from email.message import EmailMessage

from core.config import settings
from core.logging_config import Log

# In-memory test/dev outbox (never written to logs to avoid token exposure).
_DEV_OUTBOX: list[dict[str, str]] = []


def pop_dev_outbox() -> list[dict[str, str]]:
    """Return and clear dev outbox entries (used in automated verification)."""
    items = list(_DEV_OUTBOX)
    _DEV_OUTBOX.clear()
    return items


def _send_smtp_sync(recipient: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = settings.SMTP_FROM
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
        server.starttls()
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)


async def send_password_reset_email(recipient_email: str, reset_token: str) -> None:
    """Dispatch password reset instructions via SMTP or isolated dev outbox."""
    reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={reset_token}"
    subject = f"{settings.APP_NAME} — Password Reset Instructions"
    body = (
        "We received a request to reset your password.\n\n"
        f"Reset your password using this single-use link (valid for 30 minutes):\n{reset_url}\n\n"
        "If you did not request this change, you can safely ignore this message."
    )

    if settings.SMTP_HOST.strip():
        try:
            await asyncio.to_thread(_send_smtp_sync, recipient_email, subject, body)
            Log.info("Password reset email dispatched")
        except Exception as exc:
            Log.error(
                "Failed to send password reset email",
                extra={"error": type(exc).__name__},
            )
        return

    # Local dev / test fallback: keep token off stdout logs and store in bounded in-memory outbox.
    _DEV_OUTBOX.append(
        {
            "to": recipient_email,
            "subject": subject,
            "reset_token": reset_token,
            "reset_url": reset_url,
        }
    )
    if len(_DEV_OUTBOX) > 50:
        _DEV_OUTBOX.pop(0)
    Log.info("Password reset prepared in dev outbox (SMTP_HOST not configured)")
