'use client'

import { useQuery } from '@tanstack/react-query'

import { getAnalyticsOverviewAction, getLinkAnalyticsAction } from '@/api-actions/analyticsActions'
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
