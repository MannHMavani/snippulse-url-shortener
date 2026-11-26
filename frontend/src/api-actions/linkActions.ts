import api from '@/api/api'
import type { ApiEnvelope } from '@/types/apiTypes'
import type {
  AbuseReportPayload,
  BulkLinksPayload,
  BulkLinksResult,
  ClaimLinksPayload,
  ClaimLinksResult,
  CreateLinkPayload,
  CreatedLinkResult,
  LinkStatusFilter,
  PaginatedLinksResult,
  ShortUrlItem,
  UpdateLinkPayload
} from '@menu/components/links/types/linkTypes'

export async function createShortLinkAction(payload: CreateLinkPayload): Promise<CreatedLinkResult> {
  const response = await api.post<ApiEnvelope<CreatedLinkResult>>('/links', payload)
  return response.data.data
}

export async function listUserLinksAction(params: {
  limit?: number
  offset?: number
  search?: string
  status?: LinkStatusFilter
}): Promise<PaginatedLinksResult> {
  const response = await api.get<ApiEnvelope<PaginatedLinksResult>>('/links', { params })
  return response.data.data
}

export async function updateUserLinkAction(
  linkId: number,
  payload: UpdateLinkPayload
): Promise<ShortUrlItem> {
  const response = await api.patch<ApiEnvelope<ShortUrlItem>>(`/links/${linkId}`, payload)
  return response.data.data
}

export async function deleteUserLinkAction(linkId: number): Promise<void> {
  await api.delete(`/links/${linkId}`)
}

export async function claimAnonymousLinksAction(
  payload: ClaimLinksPayload
): Promise<ClaimLinksResult> {
  const response = await api.post<ApiEnvelope<ClaimLinksResult>>('/links/claim', payload)
  return response.data.data
}

export async function submitAbuseReportAction(payload: AbuseReportPayload): Promise<string> {
  const response = await api.post<ApiEnvelope<{ reported: boolean }>>('/links/report', payload)
  return response.data.message
}

export async function bulkUpdateLinksAction(
  payload: BulkLinksPayload
): Promise<BulkLinksResult> {
  const response = await api.post<ApiEnvelope<BulkLinksResult>>('/links/bulk', payload)
  return response.data.data
}
