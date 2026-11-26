import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  createCustomDomainAction,
  deleteCustomDomainAction,
  listCustomDomainsAction,
  updateCustomDomainAction,
  verifyCustomDomainAction
} from '@/api-actions/domainActions'
import type {
  CreateCustomDomainPayload,
  UpdateCustomDomainPayload
} from '@menu/components/domains/types/domainTypes'

export function useCustomDomainsList(
  verifiedOnly = false,
  options?: { enabled?: boolean }
) {
  return useQuery({
    queryKey: ['custom-domains', { verifiedOnly }],
    queryFn: () => listCustomDomainsAction(verifiedOnly),
    enabled: options?.enabled ?? true,
    staleTime: 60_000
  })
}

export function useCustomDomainMutations() {
  const queryClient = useQueryClient()

  const invalidateDomainsAndLinks = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['custom-domains'] }),
      queryClient.invalidateQueries({ queryKey: ['links'] })
    ])
  }

  const createMutation = useMutation({
    mutationFn: (payload: CreateCustomDomainPayload) => createCustomDomainAction(payload),
    onSuccess: invalidateDomainsAndLinks
  })

  const verifyMutation = useMutation({
    mutationFn: (domainId: number) => verifyCustomDomainAction(domainId),
    onSuccess: invalidateDomainsAndLinks
  })

  const updateMutation = useMutation({
    mutationFn: ({
      domainId,
      payload
    }: {
      domainId: number
      payload: UpdateCustomDomainPayload
    }) => updateCustomDomainAction(domainId, payload),
    onSuccess: invalidateDomainsAndLinks
  })

  const deleteMutation = useMutation({
    mutationFn: (domainId: number) => deleteCustomDomainAction(domainId),
    onSuccess: invalidateDomainsAndLinks
  })

  return {
    createMutation,
    verifyMutation,
    updateMutation,
    deleteMutation
  }
}
