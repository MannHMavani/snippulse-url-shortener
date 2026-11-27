"""Pydantic V2 schemas for link creation, updates, claiming, abuse reports, and responses."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from core.schemas.base import ORMBaseSchema

RoutingMode = Literal["standard", "smart", "ab_test"]


class RoutingRuleInput(BaseModel):
    """Single conditional redirect rule (AND logic across non-empty matchers)."""

    label: str = Field(min_length=1, max_length=80)
    countries: list[str] = Field(default_factory=list, max_length=50)
    os_list: list[str] = Field(default_factory=list, max_length=20)
    device_types: list[str] = Field(default_factory=list, max_length=10)
    target_url: str = Field(min_length=1, max_length=2048)

    @field_validator("label", "target_url", mode="before")
    @classmethod
    def _strip_text(cls, value: str | None) -> str:
        return (value or "").strip()

    @field_validator("countries")
    @classmethod
    def _normalize_countries(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            code = str(item).strip().upper()
            if len(code) == 2 and code.isalpha() and code not in cleaned:
                cleaned.append(code)
        return cleaned

    @field_validator("os_list", "device_types")
    @classmethod
    def _normalize_str_list(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            norm = str(item).strip()
            if norm and norm not in cleaned:
                cleaned.append(norm[:64])
        return cleaned

    @model_validator(mode="after")
    def _ensure_at_least_one_condition(self) -> "RoutingRuleInput":
        if not (self.countries or self.os_list or self.device_types):
            raise ValueError(
                "Each smart routing rule must specify at least one Country, OS, or Device."
            )
        return self


class RoutingRuleResponse(BaseModel):
    """Serialized smart routing rule."""

    priority: int
    label: str
    countries: list[str]
    os_list: list[str]
    device_types: list[str]
    target_url: str


class AbVariantInput(BaseModel):
    """Single weighted A/B split test destination."""

    label: str = Field(min_length=1, max_length=80)
    weight: int = Field(ge=1, le=100)
    target_url: str = Field(min_length=1, max_length=2048)

    @field_validator("label", "target_url", mode="before")
    @classmethod
    def _strip_text(cls, value: str | None) -> str:
        return (value or "").strip()


class AbVariantResponse(BaseModel):
    """Serialized A/B split test variant."""

    label: str
    weight: int
    target_url: str


class TagItem(BaseModel):
    """User-scoped campaign tag."""

    id: int
    name: str
    color: str = "#6366F1"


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
    password: str | None = Field(default=None, max_length=128)
    is_one_time: bool = Field(default=False)
    og_title: str | None = Field(default=None, max_length=120)
    og_description: str | None = Field(default=None, max_length=300)
    og_image_url: str | None = Field(default=None, max_length=2048)
    routing_mode: RoutingMode = Field(default="standard")
    routing_rules: list[RoutingRuleInput] = Field(default_factory=list, max_length=20)
    ab_variants: list[AbVariantInput] = Field(default_factory=list, max_length=5)
    tags: list[str] = Field(default_factory=list, max_length=10)
    turnstile_token: str | None = Field(default=None, max_length=4096)

    @field_validator(
        "custom_alias",
        "title",
        "turnstile_token",
        "password",
        "og_title",
        "og_description",
        "og_image_url",
        mode="before",
    )
    @classmethod
    def _strip_empty_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = str(value).strip()
        return stripped or None

    @field_validator("password")
    @classmethod
    def _validate_password(cls, value: str | None) -> str | None:
        if value is not None and len(value) < 4:
            raise ValueError("Passphrase must be between 4 and 128 characters.")
        return value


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
    password: str | None = Field(default=None, max_length=128)
    clear_password: bool = False
    is_one_time: bool | None = None
    og_title: str | None = Field(default=None, max_length=120)
    clear_og_title: bool = False
    og_description: str | None = Field(default=None, max_length=300)
    clear_og_description: bool = False
    og_image_url: str | None = Field(default=None, max_length=2048)
    clear_og_image_url: bool = False
    routing_mode: RoutingMode | None = None
    routing_rules: list[RoutingRuleInput] | None = Field(default=None, max_length=20)
    ab_variants: list[AbVariantInput] | None = Field(default=None, max_length=5)
    tags: list[str] | None = Field(default=None, max_length=10)

    @field_validator(
        "title", "password", "og_title", "og_description", "og_image_url", mode="before"
    )
    @classmethod
    def _strip_optional_strings(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return str(value).strip() or None

    @field_validator("password")
    @classmethod
    def _validate_password(cls, value: str | None) -> str | None:
        if value is not None and len(value) < 4:
            raise ValueError("Passphrase must be between 4 and 128 characters.")
        return value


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
    has_password: bool = False
    is_one_time: bool = False
    og_title: str | None = None
    og_description: str | None = None
    og_image_url: str | None = None
    routing_mode: RoutingMode = "standard"
    routing_rules: list[RoutingRuleResponse] = []
    ab_variants: list[AbVariantResponse] = []
    tags: list[TagItem] = []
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
    has_password: bool = False
    is_one_time: bool = False
    og_title: str | None = None
    og_description: str | None = None
    og_image_url: str | None = None
    routing_mode: RoutingMode = "standard"
    routing_rules: list[RoutingRuleResponse] = []
    ab_variants: list[AbVariantResponse] = []
    tags: list[TagItem] = []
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
QrPresetLogo = Literal["none", "snippulse", "sparkles", "shopping_bag", "shield"]


class LinkUnlockRequest(BaseModel):
    """Payload to unlock a password-protected link."""

    password: str = Field(min_length=1, max_length=128)
    source: Literal["direct", "qr"] = "direct"

    @field_validator("password", mode="before")
    @classmethod
    def _strip_password(cls, value: str | None) -> str:
        return (value or "").strip()


class LinkConsumeRequest(BaseModel):
    """Payload to open and consume a one-time burn link."""

    source: Literal["direct", "qr"] = "direct"


class LinkGateInfoResponse(BaseModel):
    """Safe public metadata returned for protected link gate screens."""

    short_code: str
    title: str | None = None
    gate_type: Literal["password", "burn"]


class FetchMetadataRequest(BaseModel):
    """Payload to extract Open Graph metadata from an SSRF-safe URL."""

    url: str = Field(min_length=1, max_length=2048)


class UrlMetadataResponse(BaseModel):
    """Extracted Open Graph metadata from destination page."""

    og_title: str | None = None
    og_description: str | None = None
    og_image_url: str | None = None


class BulkCsvImportRowError(BaseModel):
    """Single row failure recorded during CSV link import."""

    row_number: int
    original_url: str
    error: str


class BulkCsvImportResponse(BaseModel):
    """Summary returned by POST /links/import."""

    created_count: int
    failed_count: int
    created_links: list[ShortUrlResponse]
    errors: list[BulkCsvImportRowError]


class BulkQrZipRequest(BaseModel):
    """Request payload for batch QR code ZIP export."""

    link_ids: list[int] = Field(min_length=1, max_length=100)
    format: QrFormat = "png"
    size: int = Field(default=10, ge=4, le=20)
    fg: str = "#0F172A"
    bg: str = "#FFFFFF"
    ecc: QrEccLevel = "M"
    preset_logo: QrPresetLogo = "none"

    @field_validator("link_ids")
    @classmethod
    def _validate_positive_unique_ids(cls, value: list[int]) -> list[int]:
        unique_ids = list(dict.fromkeys(value))
        int64_max = 9_223_372_036_854_775_807
        if any(link_id <= 0 or link_id > int64_max for link_id in unique_ids):
            raise ValueError("All link IDs must be positive integers within the int64 range.")
        return unique_ids
