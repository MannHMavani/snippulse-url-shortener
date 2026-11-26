export type LinkStatusFilter = 'all' | 'active' | 'paused' | 'scheduled' | 'expired'

export interface CreateLinkPayload {
  original_url: string
  custom_alias?: string
  domain_id?: number | null
  title?: string
  activates_at?: string
  expires_at?: string
  max_clicks?: number
  turnstile_token?: string
}

export interface UpdateLinkPayload {
  original_url?: string
  title?: string
  is_active?: boolean
  activates_at?: string
  clear_activates_at?: boolean
  expires_at?: string
  clear_expires_at?: boolean
  max_clicks?: number
  clear_max_clicks?: boolean
}

export interface CreatedLinkResult {
  id: number | null
  short_code: string
  domain_id?: number | null
  domain?: string | null
  short_url: string
  original_url: string
  title: string | null
  is_custom_alias: boolean
  activates_at: string | null
  expires_at: string | null
  max_clicks: number | null
  claim_token: string | null
  created_at: string
}

export interface ShortUrlItem {
  id: number
  short_code: string
  domain_id?: number | null
  domain?: string | null
  short_url: string
  original_url: string
  title: string | null
  is_custom_alias: boolean
  is_active: boolean
  activates_at: string | null
  expires_at: string | null
  max_clicks: number | null
  click_count: number
  last_clicked_at: string | null
  created_at: string
  updated_at: string
}

export interface PaginatedLinksResult {
  items: ShortUrlItem[]
  total: number
  limit: number
  offset: number
}

export interface ClaimLinksPayload {
  claims: Array<{ short_code: string; claim_token: string }>
}

export interface ClaimLinksResult {
  claimed_count: number
  claimed_codes: string[]
}

export interface AbuseReportPayload {
  short_code: string
  reason: 'phishing' | 'malware' | 'spam' | 'illegal' | 'other'
  details?: string
}

export type BulkLinkAction = 'pause' | 'resume' | 'delete'

export interface BulkLinksPayload {
  link_ids: number[]
  action: BulkLinkAction
}

export interface BulkLinksResult {
  action: BulkLinkAction
  updated_count: number
}
