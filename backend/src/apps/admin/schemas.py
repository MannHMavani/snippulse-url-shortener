"""Pydantic schemas for admin moderation, blocklist management, and safety scanner."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from core.schemas.base import ORMBaseSchema


class AdminOverviewResponse(BaseModel):
    """System-wide abuse and security moderation metrics."""

    open_reports: int
    resolved_reports: int
    dismissed_reports: int
    blocked_domains_count: int
    safe_browsing_configured: bool


class AdminAbuseReportItem(BaseModel):
    """Detailed abuse report with attached link metadata and audit fields."""

    id: int
    short_code: str
    short_url_id: int | None
    reason: str
    details: str | None
    status: str
    reporter_ip_hash: str
    reviewed_by_id: int | None
    reviewed_by_email: str | None
    reviewed_at: datetime | None
    resolution_note: str | None
    created_at: datetime

    # Associated link metadata
    link_original_url: str | None
    link_is_active: bool | None
    link_deleted: bool | None
    link_click_count: int | None
    open_sibling_count: int


class PaginatedAbuseReportsResponse(BaseModel):
    """Paginated abuse reports list."""

    items: list[AdminAbuseReportItem]
    total: int
    limit: int
    offset: int


class ModerateReportRequest(BaseModel):
    """Action payload for moderating a reported short code."""

    action: Literal["pause_and_resolve", "delete_and_block", "dismiss"]
    resolution_note: str | None = Field(default=None, max_length=500)


class ModerateReportResponse(BaseModel):
    """Result of moderation action."""

    report_id: int
    short_code: str
    action_taken: str
    resolved_sibling_count: int
    link_status: str | None


class BlockedDomainItem(ORMBaseSchema):
    """Blocked domain record."""

    id: int
    domain: str
    reason: str | None
    created_at: datetime


class PaginatedBlockedDomainsResponse(BaseModel):
    """Paginated blocked domains list."""

    items: list[BlockedDomainItem]
    total: int
    limit: int
    offset: int


class AddBlockedDomainRequest(BaseModel):
    """Add new blocked domain payload."""

    domain: str = Field(min_length=3, max_length=253)
    reason: str | None = Field(default=None, max_length=255)
    pause_existing_links: bool = True


class AddBlockedDomainResponse(BaseModel):
    """Response after adding a blocked domain."""

    domain: BlockedDomainItem
    paused_links_count: int


class SafetyScanRequest(BaseModel):
    """Safety scan query payload."""

    url: str | None = None
    report_id: int | None = None
    bypass_cache: bool = True


class SafetyScanResponse(BaseModel):
    """Multi-layer threat inspection breakdown."""

    target_url: str
    host: str
    safe: bool
    blocked_by: str | None
    matched_domain: str | None
    threat_types: list[str]
    safe_browsing_configured: bool
    safe_browsing_status: str
    details: str | None
