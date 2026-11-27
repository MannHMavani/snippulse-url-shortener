"""Analytics Pydantic V2 schemas."""

from datetime import datetime

from pydantic import BaseModel


class DailyClickPoint(BaseModel):
    """Single day bucket for time-series click charts."""

    date: str
    clicks: int
    unique_visitors: int
    qr_clicks: int = 0
    direct_clicks: int = 0


class BreakdownItem(BaseModel):
    """Aggregated dimension count (referrer, browser, OS, device, or country)."""

    label: str
    count: int


class RouteBreakdownItem(BaseModel):
    """Aggregated performance metrics per smart routing rule or A/B variant."""

    label: str
    clicks: int
    unique_visitors: int


class AnalyticsOverviewResponse(BaseModel):
    """Account-wide link and click KPIs with daily time-series."""

    total_links: int
    active_links: int
    total_clicks: int
    period_clicks: int
    unique_visitors: int
    days: int
    start_date: str
    end_date: str
    daily_series: list[DailyClickPoint]


class LinkSummaryInfo(BaseModel):
    """Owned link metadata attached to link-level analytics."""

    id: int
    short_code: str
    short_url: str
    original_url: str
    title: str | None
    is_active: bool
    activates_at: datetime | None
    expires_at: datetime | None
    max_clicks: int | None
    click_count: int
    created_at: datetime


class LinkAnalyticsResponse(BaseModel):
    """Per-link analytics payload with KPIs, daily chart, and dimension breakdowns."""

    link: LinkSummaryInfo
    days: int
    start_date: str
    end_date: str
    period_clicks: int
    unique_visitors: int
    daily_series: list[DailyClickPoint]
    top_referrers: list[BreakdownItem]
    browsers: list[BreakdownItem]
    operating_systems: list[BreakdownItem]
    devices: list[BreakdownItem]
    countries: list[BreakdownItem]
    sources: list[BreakdownItem] = []
    route_breakdown: list[RouteBreakdownItem] = []


class LiveClickEvent(BaseModel):
    """Anonymized real-time click payload published over Redis Pub/Sub & SSE."""

    short_url_id: int
    short_code: str
    domain_id: int | None = None
    domain: str | None = None
    title: str | None = None
    country: str | None = None
    city: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    browser: str = "Unknown"
    os: str = "Unknown"
    device_type: str = "Other"
    referrer_domain: str | None = None
    source: str = "direct"
    route_label: str | None = None
    clicked_at: str


class LiveSnapshotResponse(BaseModel):
    """Initial snapshot sent when opening the live SSE stream."""

    recent_clicks: list[LiveClickEvent]
    country_counts: dict[str, int]
    unresolved_count: int


class CampaignSummaryItem(BaseModel):
    """Per-tag aggregated KPI summary for /analytics/campaigns."""

    id: int
    name: str
    color: str
    link_count: int
    total_clicks: int
    period_clicks: int
    unique_visitors: int


class CampaignTopLinkItem(BaseModel):
    """Top-performing link within a campaign tag."""

    id: int
    short_code: str
    short_url: str
    title: str | None
    period_clicks: int
    total_clicks: int


class CampaignAnalyticsResponse(BaseModel):
    """Detailed combined analytics for all links under a campaign tag."""

    tag_id: int
    name: str
    color: str
    link_count: int
    total_clicks: int
    period_clicks: int
    unique_visitors: int
    days: int
    start_date: str
    end_date: str
    daily_series: list[DailyClickPoint]
    top_referrers: list[BreakdownItem]
    browsers: list[BreakdownItem]
    operating_systems: list[BreakdownItem]
    devices: list[BreakdownItem]
    countries: list[BreakdownItem]
    sources: list[BreakdownItem] = []
    top_links: list[CampaignTopLinkItem] = []
