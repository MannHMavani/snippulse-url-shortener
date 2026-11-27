'use client'

import { useQuery } from '@tanstack/react-query'

import {
  getAnalyticsOverviewAction,
  getCampaignAnalyticsAction,
  getLinkAnalyticsAction,
  listCampaignsAction
} from '@/api-actions/analyticsActions'
import type { AnalyticsDateFilter } from '@menu/components/analytics/types/analyticsTypes'

export function useAnalyticsOverview(filter: AnalyticsDateFilter) {
  return useQuery({
    queryKey: ['analytics-overview', filter.days, filter.startDate ?? null, filter.endDate ?? null],
    queryFn: () => getAnalyticsOverviewAction(filter)
  })
}

export function useLinkAnalytics(linkId: number, filter: AnalyticsDateFilter) {
  return useQuery({
    queryKey: [
      'link-analytics',
      linkId,
      filter.days,
      filter.startDate ?? null,
      filter.endDate ?? null
    ],
    queryFn: () => getLinkAnalyticsAction(linkId, filter),
    enabled: Number.isFinite(linkId) && linkId > 0
  })
}

export function useCampaignsList(filter: AnalyticsDateFilter) {
  return useQuery({
    queryKey: ['campaigns', filter.days, filter.startDate ?? null, filter.endDate ?? null],
    queryFn: () => listCampaignsAction(filter)
  })
}

export function useCampaignDetail(tagName: string | null, filter: AnalyticsDateFilter) {
  return useQuery({
    queryKey: [
      'campaign-detail',
      tagName,
      filter.days,
      filter.startDate ?? null,
      filter.endDate ?? null
    ],
    queryFn: () => getCampaignAnalyticsAction(tagName as string, filter),
    enabled: Boolean(tagName)
  })
}
