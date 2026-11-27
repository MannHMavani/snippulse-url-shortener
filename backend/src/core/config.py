"""Centralized application settings singleton."""

import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
MIN_SECRET_LENGTH = 32

_EPHEMERAL_SECRETS: dict[str, str] = {}


def _resolve_secret(
    configured_value: str,
    env_label: str,
    local_filename: str,
    environment: str,
) -> str:
    """Resolve cryptographic secret with multi-tiered fallback.

    1. Configured environment/.env value.
    2. Fail fast in production/staging if missing or weak.
    3. Local gitignored key file or ephemeral CSPRNG value in dev/test.
    """
    value = (configured_value or "").strip()
    if value:
        if len(value) < MIN_SECRET_LENGTH:
            if environment in {"production", "staging"}:
                raise RuntimeError(
                    f"{env_label} must be at least {MIN_SECRET_LENGTH} characters in {environment}."
                )
        else:
            return value

    if environment in {"production", "staging"}:
        raise RuntimeError(
            f"{env_label} is required in {environment} and must not use a fallback."
        )

    local_file = BACKEND_ROOT / local_filename
    if local_file.is_file():
        file_secret = local_file.read_text(encoding="utf-8").strip()
        if len(file_secret) >= MIN_SECRET_LENGTH:
            return file_secret

    if env_label not in _EPHEMERAL_SECRETS:
        from core.logging_config import Log

        Log.warning(
            "Generating ephemeral instance-isolated secret for %s (%s mode).",
            env_label,
            environment,
        )
        _EPHEMERAL_SECRETS[env_label] = secrets.token_hex(32)

    return _EPHEMERAL_SECRETS[env_label]


class Settings(BaseSettings):
    """Application settings loaded once from environment and .env."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"
    APP_NAME: str = "URL Shortener API"
    API_VERSION: str = "v1"
    ALLOW_OPENAPI: bool = True

    # Database
    DATABASE_URL: str = ""
    ALEMBIC_DATABASE_URL: str = ""

    # Redis
    REDIS_URL: str = "redis://127.0.0.1:6379/0"
    REDIS_CACHE_TTL_SECONDS: int = Field(default=300, ge=10, le=86400)
    REDIS_NEGATIVE_TTL_SECONDS: int = Field(default=30, ge=5, le=3600)
    CLICK_STREAM_BATCH_SIZE: int = Field(default=100, ge=1, le=2000)
    CLICK_STREAM_FLUSH_INTERVAL_SECONDS: float = Field(default=2.0, ge=0.2, le=60.0)

    # Origins & Domains
    SHORT_BASE_URL: str = "http://127.0.0.1:3000"
    FRONTEND_URL: str = "http://127.0.0.1:3000"
    CORS_ORIGINS: list[str] = Field(
        default_factory=lambda: ["http://127.0.0.1:3000", "http://localhost:3000"]
    )
    TRUSTED_PROXIES: list[str] = Field(
        default_factory=lambda: [
            "127.0.0.1/32",
            "::1/128",
            "10.0.0.0/8",
            "172.16.0.0/12",
            "192.168.0.0/16",
        ]
    )
    CUSTOM_DOMAIN_CNAME_TARGET: str = "cname.snippulse.local"
    MAX_CUSTOM_DOMAINS_PER_USER: int = Field(default=10, ge=1, le=100)
    CUSTOM_DOMAIN_CACHE_TTL_SECONDS: int = Field(default=300, ge=10, le=86400)

    # Auth & Cryptography
    JWT_SECRET_KEY: str = ""
    IP_HASH_SECRET: str = ""
    JWT_ACCESS_EXPIRE_MINUTES: int = Field(default=15, ge=5, le=120)
    JWT_REFRESH_EXPIRE_DAYS: int = Field(default=7, ge=1, le=30)
    ENABLE_HIBP_CHECK: bool = True
    SAFE_BROWSING_API_KEY: str = ""
    GEOIP_DB_PATH: str = ""

    # Google OAuth 2.0
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = ""

    # Optional SMTP
    SMTP_HOST: str = ""
    SMTP_PORT: int = Field(default=587, ge=1, le=65535)
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@snippulse.local"

    # Cookies
    # TODO(security): Enforce COOKIE_SECURE=true and COOKIE_PREFIX=__Host- behind HTTPS in prod.
    COOKIE_SECURE: bool = False
    COOKIE_PREFIX: str = "urlshort_"
    COOKIE_SAMESITE: Literal["lax", "strict"] = "lax"
    LINK_UNLOCK_COOKIE_EXPIRE_SECONDS: int = Field(default=3600, ge=60, le=86400)

    # Rate Limiting & Bot Protection
    RATE_LIMIT_CREATE_PER_MIN: int = Field(default=20, ge=1, le=1000)
    RATE_LIMIT_AUTH_PER_MIN: int = Field(default=15, ge=1, le=500)
    RATE_LIMIT_REDIRECT_PER_MIN: int = Field(default=120, ge=10, le=10000)
    RATE_LIMIT_UNLOCK_FAIL_PER_MIN: int = Field(default=5, ge=1, le=100)
    RATE_LIMIT_METADATA_FETCH_PER_MIN: int = Field(default=15, ge=1, le=200)
    TURNSTILE_SECRET_KEY: str = ""

    # HTTP / Middleware
    REQUEST_TIMEOUT_SECONDS: float = Field(default=15.0, ge=1.0, le=120.0)
    TRUST_PROXY_HEADERS: bool = True

    @field_validator("CORS_ORIGINS", "TRUSTED_PROXIES", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            raw = value.strip()
            if raw.startswith("["):
                import json

                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            return [item.strip() for item in raw.split(",") if item.strip()]
        return value

    @property
    def openapi_enabled(self) -> bool:
        """Disable OpenAPI documentation automatically in production."""
        return self.ALLOW_OPENAPI and self.ENVIRONMENT != "production"

    @property
    def cookie_secure(self) -> bool:
        """Always enforce Secure cookies in production/staging."""
        return self.COOKIE_SECURE or self.ENVIRONMENT in {"production", "staging"}

    @property
    def effective_cookie_prefix(self) -> str:
        """Use __Host- prefix whenever cookies are Secure-flagged over HTTPS."""
        if self.cookie_secure:
            return "__Host-"
        return self.COOKIE_PREFIX

    @property
    def access_cookie_name(self) -> str:
        return f"{self.effective_cookie_prefix}access_token"

    @property
    def refresh_cookie_name(self) -> str:
        return f"{self.effective_cookie_prefix}refresh_token"

    @property
    def csrf_cookie_name(self) -> str:
        return f"{self.effective_cookie_prefix}csrf_token"

    @property
    def internal_hosts(self) -> frozenset[str]:
        """Normalized hostnames belonging to this application to prevent redirect loops."""
        hosts: set[str] = set()
        for url in (self.SHORT_BASE_URL, self.FRONTEND_URL):
            parsed = urlsplit(url)
            if parsed.hostname:
                hosts.add(parsed.hostname.lower())
        return frozenset(hosts)

    @property
    def google_oauth_enabled(self) -> bool:
        """Return True when Google OAuth client credentials are configured."""
        return bool(self.GOOGLE_CLIENT_ID.strip() and self.GOOGLE_CLIENT_SECRET.strip())

    @property
    def google_redirect_uri(self) -> str:
        """Return configured Google OAuth callback URI or derive same-origin proxy path."""
        configured = self.GOOGLE_REDIRECT_URI.strip()
        if configured:
            return configured
        base = self.FRONTEND_URL.strip().rstrip("/")
        return f"{base}/api/{self.API_VERSION}/auth/google/callback"

    def get_jwt_secret(self) -> str:
        """Return validated JWT signing secret."""
        return _resolve_secret(
            self.JWT_SECRET_KEY,
            "JWT_SECRET_KEY",
            ".jwt_secret",
            self.ENVIRONMENT,
        )

    def get_ip_hash_secret(self) -> str:
        """Return validated HMAC secret for visitor IP anonymization."""
        return _resolve_secret(
            self.IP_HASH_SECRET,
            "IP_HASH_SECRET",
            ".ip_hash_secret",
            self.ENVIRONMENT,
        )


@lru_cache
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()


settings = get_settings()
