"""Pydantic V2 schemas for link creation, updates, claiming, abuse reports, and responses."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from core.schemas.base import ORMBaseSchema


class CreateLinkRequest(BaseModel):
    """Payload for anonymous or authenticated short link creation."""

    original_url: str = Field(min_length=1, max_length=2048)
    custom_alias: str | None = Field(default=None, max_length=50)
    title: str | None = Field(default=None, max_length=200)
    activates_at: datetime | None = None
    expires_at: datetime | None = None
    max_clicks: int | None = Field(default=None, ge=1, le=10_000_000)
    domain_id: int | None = Field(
        default=None,
        description="Optional custom domain ID for branded link",
    )
    turnstile_token: str | None = Field(default=None, max_length=4096)

    @field_validator("custom_alias", "title", "turnstile_token", mode="before")
    @classmethod
    def _strip_empty_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = str(value).strip()
        return stripped or None


class UpdateLinkRequest(BaseModel):
    """Payload for editing an existing owned short link."""

    original_url: str | None = Field(default=None, min_length=1, max_length=2048)
    title: str | None = Field(default=None, max_length=200)
    is_active: bool | None = None
    activates_at: datetime | None = None
    clear_activates_at: bool = False
    expires_at: datetime | None = None
    clear_expires_at: bool = False
    max_clicks: int | None = Field(default=None, ge=1, le=10_000_000)
    clear_max_clicks: bool = False

    @field_validator("title", mode="before")
    @classmethod
    def _strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return str(value).strip() or None


class ShortUrlResponse(ORMBaseSchema):
    """Full short link representation returned to owners and creators."""

    id: int
    short_code: str
    domain_id: int | None = None
    domain: str | None = None
    short_url: str
    original_url: str
    title: str | None
    is_custom_alias: bool
    is_active: bool
    activates_at: datetime | None
    expires_at: datetime | None
    max_clicks: int | None
    click_count: int
    last_clicked_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PublicLinkCreatedResponse(BaseModel):
    """Minimal sanitized response returned after link creation."""

    id: int | None = None
    short_code: str
    domain_id: int | None = None
    domain: str | None = None
    short_url: str
    original_url: str
    title: str | None = None
    is_custom_alias: bool
    activates_at: datetime | None = None
    expires_at: datetime | None = None
    max_clicks: int | None = None
    claim_token: str | None = None
    created_at: datetime


class PaginatedLinksResponse(BaseModel):
    """Paginated link list response."""

    items: list[ShortUrlResponse]
    total: int
    limit: int
    offset: int


class ClaimLinkItem(BaseModel):
    """Single anonymous link claim proof."""

    short_code: str = Field(min_length=1, max_length=64)
    claim_token: str = Field(min_length=12, max_length=128)


class ClaimLinksRequest(BaseModel):
    """Batch claim payload transferring anonymous links to authenticated user."""

    claims: list[ClaimLinkItem] = Field(min_length=1, max_length=25)


class AbuseReportRequest(BaseModel):
    """Visitor-submitted abuse report for a short code."""

    short_code: str = Field(min_length=1, max_length=64)
    reason: Literal["phishing", "malware", "spam", "illegal", "other"]
    details: str | None = Field(default=None, max_length=1000)

    @field_validator("short_code", "details", mode="before")
    @classmethod
    def _strip_fields(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = str(value).strip()
        return stripped or None


BulkLinkAction = Literal["pause", "resume", "delete"]


class BulkLinksRequest(BaseModel):
    """Payload for bulk pause, resume, or soft-delete of owned short links."""

    link_ids: list[int] = Field(min_length=1, max_length=100)
    action: BulkLinkAction

    @field_validator("link_ids")
    @classmethod
    def _validate_positive_unique_ids(cls, value: list[int]) -> list[int]:
        unique_ids = list(dict.fromkeys(value))
        int64_max = 9_223_372_036_854_775_807
        if any(link_id <= 0 or link_id > int64_max for link_id in unique_ids):
            raise ValueError("All link IDs must be positive integers within the int64 range.")
        return unique_ids


LinkStatusFilter = Literal["all", "active", "paused", "expired", "scheduled"]
QrFormat = Literal["png", "svg"]
QrEccLevel = Literal["L", "M", "Q", "H"]
