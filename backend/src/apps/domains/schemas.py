"""Pydantic V2 schemas for custom domains."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CreateCustomDomainRequest(BaseModel):
    """Payload to register a new custom domain."""

    domain: str = Field(
        ...,
        min_length=3,
        max_length=253,
        description="Fully qualified domain name (e.g. go.brand.com)",
    )
    root_redirect_url: str | None = Field(
        default=None,
        max_length=2048,
        description="Optional URL to redirect visitors hitting the domain root /",
    )
    custom_404_url: str | None = Field(
        default=None,
        max_length=2048,
        description="Optional URL to redirect visitors hitting non-existent links",
    )


class UpdateCustomDomainRequest(BaseModel):
    """Payload to update custom domain settings."""

    is_active: bool | None = Field(
        default=None,
        description="Enable or disable redirect routing on this domain",
    )
    root_redirect_url: str | None = Field(
        default=None,
        max_length=2048,
        description="Updated root redirect URL (or empty string to clear)",
    )
    custom_404_url: str | None = Field(
        default=None,
        max_length=2048,
        description="Updated custom 404 URL (or empty string to clear)",
    )


class CustomDomainResponse(BaseModel):
    """Serialized custom domain representation with DNS instructions."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    domain: str
    is_verified: bool
    verified_at: datetime | None = None
    last_checked_at: datetime | None = None
    last_check_error: str | None = None
    is_active: bool
    root_redirect_url: str | None = None
    custom_404_url: str | None = None
    links_count: int = 0
    created_at: datetime
    updated_at: datetime
    cname_target: str
    txt_host: str
    txt_value: str


class VerifyCustomDomainResponse(BaseModel):
    """Detailed DNS verification result."""

    verified: bool
    txt_verified: bool
    cname_verified: bool
    message: str
    domain: str


class ResolveRootResponse(BaseModel):
    """Public domain root resolution response for edge routing."""

    found: bool
    root_redirect_url: str | None = None
    custom_404_url: str | None = None
