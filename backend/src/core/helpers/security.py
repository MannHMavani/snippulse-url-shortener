"""Cryptographic helpers for Argon2id passwords, HIBP checks, CSRF, and digests."""

import hashlib
import hmac
import secrets

import httpx
from pwdlib import PasswordHash

from core.config import settings
from core.constants.messages.validation_errors.auth import (
    MESSAGE_ERROR_PASSWORD_BREACHED,
    MESSAGE_ERROR_PASSWORD_TOO_LONG,
    MESSAGE_ERROR_PASSWORD_TOO_SHORT,
    MESSAGE_ERROR_PASSWORD_WEAK,
)
from core.logging_config import Log
from core.response import APIBadRequest

_password_hasher = PasswordHash.recommended()

# Precomputed once at import time so unknown-email login timing matches Argon2id verification.
DUMMY_PASSWORD_HASH: str = _password_hasher.hash("dummy-timing-constant-password-placeholder")

_COMMON_WEAK_PASSWORDS = frozenset(
    {
        "1234567890",
        "0123456789",
        "password123",
        "password1234",
        "qwertyuiop",
        "abcdefghij",
        "letmein1234",
        "admin12345",
        "welcome123",
    }
)


def validate_password_strength(password: str) -> None:
    """Validate password length and reject trivially weak/repeated strings."""
    if len(password) < 10:
        raise APIBadRequest(MESSAGE_ERROR_PASSWORD_TOO_SHORT, error_code="PASSWORD_TOO_SHORT")
    if len(password) > 128:
        raise APIBadRequest(MESSAGE_ERROR_PASSWORD_TOO_LONG, error_code="PASSWORD_TOO_LONG")
    if not password.strip() or len(set(password)) < 3:
        raise APIBadRequest(MESSAGE_ERROR_PASSWORD_WEAK, error_code="PASSWORD_WEAK")
    if password.lower().strip() in _COMMON_WEAK_PASSWORDS:
        raise APIBadRequest(MESSAGE_ERROR_PASSWORD_WEAK, error_code="PASSWORD_WEAK")


async def check_pwned_password(password: str) -> bool:
    """Query HaveIBeenPwned range API using k-anonymity (5-char SHA-1 prefix only)."""
    if not settings.ENABLE_HIBP_CHECK:
        return False

    digest = hashlib.sha1(password.encode("utf-8"), usedforsecurity=False).hexdigest().upper()
    prefix, suffix = digest[:5], digest[5:]

    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get(
                f"https://api.pwnedpasswords.com/range/{prefix}",
                headers={"Add-Padding": "true"},
            )
            if resp.status_code != 200:
                return False
            for line in resp.text.splitlines():
                parts = line.split(":", 1)
                if len(parts) == 2 and parts[0].strip() == suffix:
                    if int(parts[1].strip()) > 0:
                        return True
    except Exception as exc:
        Log.warning("HIBP range lookup skipped", extra={"error": type(exc).__name__})
    return False


async def validate_password_not_breached(password: str) -> None:
    """Validate strength and reject passwords found in known breach corpuses."""
    validate_password_strength(password)
    if await check_pwned_password(password):
        raise APIBadRequest(MESSAGE_ERROR_PASSWORD_BREACHED, error_code="PASSWORD_BREACHED")


def hash_password(password: str) -> str:
    """Hash plaintext password using Argon2id with unique per-password salt."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify plaintext password against stored Argon2id hash."""
    try:
        return _password_hasher.verify(password, password_hash)
    except Exception:
        return False


def sha256_hex(value: str) -> str:
    """Return lowercase SHA-256 hex digest for API keys, claim tokens, and reset tokens."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_ip(ip_address: str) -> str:
    """Return privacy-safe HMAC-SHA256 digest of a client IP address."""
    secret_bytes = settings.get_ip_hash_secret().encode("utf-8")
    return hmac.new(secret_bytes, ip_address.encode("utf-8"), hashlib.sha256).hexdigest()


def generate_csrf_token() -> str:
    """Generate a cryptographically random double-submit CSRF token."""
    return secrets.token_urlsafe(32)


def verify_csrf_tokens(cookie_token: str | None, header_token: str | None) -> bool:
    """Compare CSRF cookie and header tokens in constant time."""
    if not cookie_token or not header_token:
        return False
    if len(cookie_token) < 16 or len(header_token) < 16:
        return False
    return hmac.compare_digest(cookie_token, header_token)
