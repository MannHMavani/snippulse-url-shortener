import api from '@/api/api'
import type { ApiEnvelope } from '@/types/apiTypes'
import type {
  ApiKeyItem,
  AuthCredentialsPayload,
  AuthProvidersStatus,
  ChangePasswordPayload,
  CreateApiKeyPayload,
  CreatedApiKeyResult,
  ForgotPasswordPayload,
  ResetPasswordPayload,
  UserProfile
} from '@/types/authTypes'
import { clearInMemoryCsrfToken, setInMemoryCsrfToken } from '@/utils/tokenactions'

export async function fetchAuthProvidersAction(): Promise<AuthProvidersStatus> {
  const response = await api.get<ApiEnvelope<AuthProvidersStatus>>('/auth/providers')
  return response.data.data
}

export function getGoogleAuthStartUrl(nextPath?: string): string {
  const safeNext =
    nextPath && nextPath.startsWith('/') && !nextPath.startsWith('//') ? nextPath : '/dashboard'
  return `/api/v1/auth/google/login?next=${encodeURIComponent(safeNext)}`
}

export async function fetchCsrfAction(): Promise<string | null> {
  const response = await api.get<ApiEnvelope<{ csrf_token: string }>>('/auth/csrf')
  const token = response.data?.data?.csrf_token ?? null
  setInMemoryCsrfToken(token)
  return token
}

export async function registerUserAction(payload: AuthCredentialsPayload): Promise<UserProfile> {
  const response = await api.post<ApiEnvelope<UserProfile>>('/auth/register', payload)
  return response.data.data
}

export async function loginUserAction(payload: AuthCredentialsPayload): Promise<UserProfile> {
  const response = await api.post<ApiEnvelope<UserProfile>>('/auth/login', payload)
  return response.data.data
}

export async function fetchMeAction(): Promise<UserProfile> {
  const response = await api.get<ApiEnvelope<UserProfile>>('/auth/me')
  return response.data.data
}

export async function logoutUserAction(): Promise<void> {
  try {
    await api.post('/auth/logout')
  } finally {
    clearInMemoryCsrfToken()
  }
}

export async function changePasswordAction(payload: ChangePasswordPayload): Promise<string> {
  const response = await api.post<ApiEnvelope<null>>('/auth/change-password', payload)
  return response.data.message
}

export async function forgotPasswordAction(payload: ForgotPasswordPayload): Promise<string> {
  const response = await api.post<ApiEnvelope<null>>('/auth/forgot-password', payload)
  return response.data.message
}

export async function resetPasswordAction(payload: ResetPasswordPayload): Promise<string> {
  const response = await api.post<ApiEnvelope<null>>('/auth/reset-password', payload)
  return response.data.message
}

export async function listApiKeysAction(): Promise<ApiKeyItem[]> {
  const response = await api.get<ApiEnvelope<ApiKeyItem[]>>('/auth/api-keys')
  return response.data.data
}

export async function createApiKeyAction(payload: CreateApiKeyPayload): Promise<CreatedApiKeyResult> {
  const response = await api.post<ApiEnvelope<CreatedApiKeyResult>>('/auth/api-keys', payload)
  return response.data.data
}

export async function revokeApiKeyAction(keyId: number): Promise<void> {
  await api.delete(`/auth/api-keys/${keyId}`)
}
