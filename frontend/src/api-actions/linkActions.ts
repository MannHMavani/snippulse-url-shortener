import api from '@/api/api'
import type { ApiEnvelope } from '@/types/apiTypes'
import type {
  AbuseReportPayload,
  BulkCsvImportResult,
  BulkLinksPayload,
  BulkLinksResult,
  BulkQrZipPayload,
  ClaimLinksPayload,
  ClaimLinksResult,
  ConsumeLinkPayload,
  CreateLinkPayload,
  CreatedLinkResult,
  GateInfoResult,
  LinkStatusFilter,
  PaginatedLinksResult,
  RedirectResult,
  ShortUrlItem,
  TagItem,
  UnlockLinkPayload,
  UpdateLinkPayload,
  UrlMetadataResult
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
  tag?: string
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

export async function getGateInfoAction(shortCode: string): Promise<GateInfoResult> {
  const response = await api.get<ApiEnvelope<GateInfoResult>>(`/links/${encodeURIComponent(shortCode)}/gate-info`)
  return response.data.data
}

export async function unlockLinkAction(
  shortCode: string,
  payload: UnlockLinkPayload
): Promise<RedirectResult> {
  const response = await api.post<ApiEnvelope<RedirectResult>>(
    `/links/${encodeURIComponent(shortCode)}/unlock`,
    payload
  )
  return response.data.data
}

export async function consumeBurnLinkAction(
  shortCode: string,
  payload: ConsumeLinkPayload
): Promise<RedirectResult> {
  const response = await api.post<ApiEnvelope<RedirectResult>>(
    `/links/${encodeURIComponent(shortCode)}/consume`,
    payload
  )
  return response.data.data
}

export async function fetchUrlMetadataAction(url: string): Promise<UrlMetadataResult> {
  const response = await api.post<ApiEnvelope<UrlMetadataResult>>('/links/fetch-metadata', { url })
  return response.data.data
}

export async function downloadCustomQrAction(
  shortCode: string,
  formData: FormData
): Promise<Blob> {
  const response = await api.post(`/links/qr/${encodeURIComponent(shortCode)}`, formData, {
    responseType: 'blob'
  })
  return response.data
}

export async function downloadOwnedCustomQrAction(
  linkId: number,
  formData: FormData
): Promise<Blob> {
  const response = await api.post(`/links/${linkId}/qr`, formData, {
    responseType: 'blob'
  })
  return response.data
}

export async function importLinksCsvAction(file: File): Promise<BulkCsvImportResult> {
  const formData = new FormData()
  formData.append('file', file)
  const response = await api.post<ApiEnvelope<BulkCsvImportResult>>('/links/import', formData)
  return response.data.data
}

export async function downloadBulkQrZipAction(payload: BulkQrZipPayload): Promise<Blob> {
  const response = await api.post('/links/qr-zip', payload, {
    responseType: 'blob'
  })
  return response.data
}

export async function listTagsAction(): Promise<TagItem[]> {
  const response = await api.get<ApiEnvelope<TagItem[]>>('/links/tags')
  return response.data.data
}

export async function deleteTagAction(tagId: number): Promise<void> {
  await api.delete(`/links/tags/${tagId}`)
}
