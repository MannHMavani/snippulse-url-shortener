export interface AnalyticsDateFilter {
  days: number
  startDate?: string
  endDate?: string
}

export interface DailyClickPoint {
  date: string
  clicks: number
  unique_visitors: number
  qr_clicks?: number
  direct_clicks?: number
}

export interface BreakdownItem {
  label: string
  count: number
}

export interface AnalyticsOverviewResult {
  total_links: number
  active_links: number
  total_clicks: number
  period_clicks: number
  unique_visitors: number
  days: number
  start_date: string
  end_date: string
  daily_series: DailyClickPoint[]
}

export interface LinkSummaryInfo {
  id: number
  short_code: string
  short_url: string
  original_url: string
  title: string | null
  is_active: boolean
  activates_at: string | null
  expires_at: string | null
  max_clicks: number | null
  click_count: number
  created_at: string
}

export interface LinkAnalyticsResult {
  link: LinkSummaryInfo
  days: number
  start_date: string
  end_date: string
  period_clicks: number
  unique_visitors: number
  daily_series: DailyClickPoint[]
  top_referrers: BreakdownItem[]
  sources?: BreakdownItem[]
  browsers: BreakdownItem[]
  operating_systems: BreakdownItem[]
  devices: BreakdownItem[]
  countries: BreakdownItem[]
}

export interface LiveClickEvent {
  short_url_id: number
  short_code: string
  domain_id?: number | null
  domain?: string | null
  title: string | null
  country: string | null
  city?: string | null
  latitude?: number | null
  longitude?: number | null
  browser: string
  os: string
  device_type: string
  referrer_domain: string | null
  source?: string
  clicked_at: string
}

export interface LiveSnapshotPayload {
  recent_clicks: LiveClickEvent[]
  country_counts: Record<string, number>
  unresolved_count: number
}
