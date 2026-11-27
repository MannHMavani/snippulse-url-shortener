import api from '@/api/api'
import type { ApiEnvelope } from '@/types/apiTypes'
import type {
  AnalyticsDateFilter,
  AnalyticsOverviewResult,
  CampaignAnalyticsResult,
  CampaignSummaryItem,
  LinkAnalyticsResult
} from '@menu/components/analytics/types/analyticsTypes'

function buildDateParams(filter: AnalyticsDateFilter): Record<string, string | number> {
  if (filter.startDate && filter.endDate) {
    return {
      start_date: filter.startDate,
      end_date: filter.endDate
    }
  }
  return { days: filter.days }
}

export async function getAnalyticsOverviewAction(
  filter: AnalyticsDateFilter = { days: 30 }
): Promise<AnalyticsOverviewResult> {
  const response = await api.get<ApiEnvelope<AnalyticsOverviewResult>>('/analytics/overview', {
    params: buildDateParams(filter)
  })
  return response.data.data
}

export async function getLinkAnalyticsAction(
  linkId: number,
  filter: AnalyticsDateFilter = { days: 30 }
): Promise<LinkAnalyticsResult> {
  const response = await api.get<ApiEnvelope<LinkAnalyticsResult>>(
    `/links/${linkId}/analytics`,
    { params: buildDateParams(filter) }
  )
  return response.data.data
}

export function buildLinkAnalyticsExportUrl(linkId: number, filter: AnalyticsDateFilter): string {
  const qs = new URLSearchParams()
  if (filter.startDate && filter.endDate) {
    qs.set('start_date', filter.startDate)
    qs.set('end_date', filter.endDate)
  } else {
    qs.set('days', String(filter.days))
  }
  return `/api/v1/links/${linkId}/analytics/export?${qs.toString()}`
}

export async function listCampaignsAction(
  filter: AnalyticsDateFilter = { days: 30 }
): Promise<CampaignSummaryItem[]> {
  const response = await api.get<ApiEnvelope<CampaignSummaryItem[]>>('/analytics/campaigns', {
    params: buildDateParams(filter)
  })
  return response.data.data
}

export async function getCampaignAnalyticsAction(
  tagName: string,
  filter: AnalyticsDateFilter = { days: 30 }
): Promise<CampaignAnalyticsResult> {
  const response = await api.get<ApiEnvelope<CampaignAnalyticsResult>>(
    `/analytics/campaigns/${encodeURIComponent(tagName)}`,
    { params: buildDateParams(filter) }
  )
  return response.data.data
}
