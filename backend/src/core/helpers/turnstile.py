"""Optional Cloudflare Turnstile verification helper."""

import httpx

from core.config import settings
from core.logging_config import Log

TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


async def verify_turnstile_token(token: str | None, remote_ip: str | None) -> bool:
    """Verify Turnstile challenge token when TURNSTILE_SECRET_KEY is configured."""
    secret = settings.TURNSTILE_SECRET_KEY.strip()
    if not secret:
        return True

    if not token or not token.strip():
        return False

    payload: dict[str, str] = {"secret": secret, "response": token.strip()}
    if remote_ip:
        payload["remoteip"] = remote_ip

    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.post(TURNSTILE_VERIFY_URL, data=payload)
            if resp.status_code != 200:
                return False
            data = resp.json()
            return bool(data.get("success", False))
    except Exception as exc:
        Log.warning("Turnstile verification error", extra={"error": type(exc).__name__})
        return False
