'use client'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  addBlockedDomainAction,
  getAdminOverviewAction,
  listAbuseReportsAction,
  listBlockedDomainsAction,
  moderateReportAction,
  removeBlockedDomainAction,
  runSafetyScanAction
} from '@/api-actions/adminActions'
import type {
  AddBlockedDomainRequest,
  ModerateReportRequest,
  SafetyScanRequest
} from '@menu/components/admin/types/adminTypes'

export function useAdminOverview() {
  return useQuery({
    queryKey: ['admin', 'overview'],
    queryFn: getAdminOverviewAction,
    staleTime: 10_000,
    refetchInterval: 30_000
  })
}

export function useAdminReports(params: {
  status?: string
  search?: string
  limit?: number
  offset?: number
}) {
  return useQuery({
    queryKey: ['admin', 'reports', params],
    queryFn: () => listAbuseReportsAction(params),
    staleTime: 5_000
  })
}

export function useModerateReport() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ reportId, payload }: { reportId: number; payload: ModerateReportRequest }) =>
      moderateReportAction(reportId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'reports'] })
      queryClient.invalidateQueries({ queryKey: ['admin', 'overview'] })
      queryClient.invalidateQueries({ queryKey: ['links'] })
    }
  })
}

export function useBlockedDomains(params: {
  search?: string
  limit?: number
  offset?: number
}) {
  return useQuery({
    queryKey: ['admin', 'blocked-domains', params],
    queryFn: () => listBlockedDomainsAction(params),
    staleTime: 10_000
  })
}

export function useAddBlockedDomain() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (payload: AddBlockedDomainRequest) => addBlockedDomainAction(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'blocked-domains'] })
      queryClient.invalidateQueries({ queryKey: ['admin', 'overview'] })
      queryClient.invalidateQueries({ queryKey: ['links'] })
    }
  })
}

export function useRemoveBlockedDomain() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (domainId: number) => removeBlockedDomainAction(domainId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'blocked-domains'] })
      queryClient.invalidateQueries({ queryKey: ['admin', 'overview'] })
    }
  })
}

export function useSafetyScan() {
  return useMutation({
    mutationFn: (payload: SafetyScanRequest) => runSafetyScanAction(payload)
  })
}
