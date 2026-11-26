export interface AdminOverview {
  open_reports: number
  resolved_reports: number
  dismissed_reports: number
  blocked_domains_count: number
  safe_browsing_configured: boolean
}

export interface AdminAbuseReportItem {
  id: number
  short_code: string
  short_url_id: number | null
  reason: string
  details: string | null
  status: 'open' | 'resolved' | 'dismissed'
  reporter_ip_hash: string
  reviewed_by_id: number | null
  reviewed_by_email: string | null
  reviewed_at: string | null
  resolution_note: string | null
  created_at: string
  link_original_url: string | null
  link_is_active: boolean | null
  link_deleted: boolean | null
  link_click_count: number | null
  open_sibling_count: number
}

export interface PaginatedAbuseReports {
  items: AdminAbuseReportItem[]
  total: number
  limit: number
  offset: number
}

export interface ModerateReportRequest {
  action: 'pause_and_resolve' | 'delete_and_block' | 'dismiss'
  resolution_note?: string | null
}

export interface ModerateReportResponse {
  report_id: number
  short_code: string
  action_taken: string
  resolved_sibling_count: number
  link_status: string | null
}

export interface BlockedDomainItem {
  id: number
  domain: string
  reason: string | null
  created_at: string
}

export interface PaginatedBlockedDomains {
  items: BlockedDomainItem[]
  total: number
  limit: number
  offset: number
}

export interface AddBlockedDomainRequest {
  domain: string
  reason?: string | null
  pause_existing_links?: boolean
}

export interface AddBlockedDomainResponse {
  domain: BlockedDomainItem
  paused_links_count: number
}

export interface SafetyScanRequest {
  url?: string | null
  report_id?: number | null
  bypass_cache?: boolean
}

export interface SafetyScanResponse {
  target_url: string
  host: string
  safe: boolean
  blocked_by: 'static' | 'blocklist' | 'safe_browsing' | null
  matched_domain: string | null
  threat_types: string[]
  safe_browsing_configured: boolean
  safe_browsing_status: 'clean' | 'threat' | 'unconfigured' | 'error'
  details: string | null
}
