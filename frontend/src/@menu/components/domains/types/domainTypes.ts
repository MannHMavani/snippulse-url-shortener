export interface CustomDomainItem {
  id: number
  domain: string
  is_verified: boolean
  verified_at: string | null
  last_checked_at: string | null
  last_check_error: string | null
  is_active: boolean
  root_redirect_url: string | null
  custom_404_url: string | null
  links_count: number
  created_at: string
  updated_at: string
  cname_target: string
  txt_host: string
  txt_value: string
}

export interface CreateCustomDomainPayload {
  domain: string
  root_redirect_url?: string | null
  custom_404_url?: string | null
}

export interface UpdateCustomDomainPayload {
  is_active?: boolean
  root_redirect_url?: string | null
  custom_404_url?: string | null
}

export interface VerifyCustomDomainResult {
  verified: boolean
  txt_verified: boolean
  cname_verified: boolean
  message: string
  domain: string
}
