import api from '@/api/api'
import type { ApiEnvelope } from '@/types/apiTypes'
import type {
  AddBlockedDomainRequest,
  AddBlockedDomainResponse,
  AdminOverview,
  ModerateReportRequest,
  ModerateReportResponse,
  PaginatedAbuseReports,
  PaginatedBlockedDomains,
  SafetyScanRequest,
  SafetyScanResponse
} from '@menu/components/admin/types/adminTypes'

export async function getAdminOverviewAction(): Promise<AdminOverview> {
  const response = await api.get<ApiEnvelope<AdminOverview>>('/admin/overview')
  return response.data.data
}

export async function listAbuseReportsAction(params: {
  status?: string
  search?: string
  limit?: number
  offset?: number
}): Promise<PaginatedAbuseReports> {
  const response = await api.get<ApiEnvelope<PaginatedAbuseReports>>('/admin/reports', { params })
  return response.data.data
}

export async function moderateReportAction(
  reportId: number,
  payload: ModerateReportRequest
): Promise<ModerateReportResponse> {
  const response = await api.post<ApiEnvelope<ModerateReportResponse>>(
    `/admin/reports/${reportId}/moderate`,
    payload
  )
  return response.data.data
}

export async function listBlockedDomainsAction(params: {
  search?: string
  limit?: number
  offset?: number
}): Promise<PaginatedBlockedDomains> {
  const response = await api.get<ApiEnvelope<PaginatedBlockedDomains>>('/admin/blocked-domains', {
    params
  })
  return response.data.data
}

export async function addBlockedDomainAction(
  payload: AddBlockedDomainRequest
): Promise<AddBlockedDomainResponse> {
  const response = await api.post<ApiEnvelope<AddBlockedDomainResponse>>(
    '/admin/blocked-domains',
    payload
  )
  return response.data.data
}

export async function removeBlockedDomainAction(
  domainId: number
): Promise<{ unblocked: boolean }> {
  const response = await api.delete<ApiEnvelope<{ unblocked: boolean }>>(
    `/admin/blocked-domains/${domainId}`
  )
  return response.data.data
}

export async function runSafetyScanAction(
  payload: SafetyScanRequest
): Promise<SafetyScanResponse> {
  const response = await api.post<ApiEnvelope<SafetyScanResponse>>('/admin/safety-scan', payload)
  return response.data.data
}
