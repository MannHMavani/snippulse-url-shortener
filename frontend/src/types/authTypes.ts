export type ApiKeyScope = 'links:read' | 'links:write' | 'analytics:read'

export interface UserProfile {
  id: number
  email: string
  full_name?: string | null
  auth_provider?: string
  google_linked?: boolean
  has_password?: boolean
  is_admin: boolean
  created_at: string
}

export interface AuthProvidersStatus {
  google_enabled: boolean
}

export interface AuthCredentialsPayload {
  email: string
  password: string
}

export interface ChangePasswordPayload {
  current_password?: string
  new_password: string
}

export interface ForgotPasswordPayload {
  email: string
}

export interface ResetPasswordPayload {
  token: string
  new_password: string
}

export interface ApiKeyItem {
  id: number
  name: string
  key_prefix: string
  scopes: string[]
  last_used_at: string | null
  expires_at: string | null
  revoked: boolean
  created_at: string
}

export interface CreateApiKeyPayload {
  name: string
  scopes: ApiKeyScope[]
  expires_in_days?: number
}

export interface CreatedApiKeyResult {
  api_key: ApiKeyItem
  raw_key: string
}
