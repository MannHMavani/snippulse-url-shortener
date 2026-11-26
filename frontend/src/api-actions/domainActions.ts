import api from '@/api/api'
import type {
  CreateCustomDomainPayload,
  CustomDomainItem,
  UpdateCustomDomainPayload,
  VerifyCustomDomainResult
} from '@menu/components/domains/types/domainTypes'

export async function listCustomDomainsAction(
  verifiedOnly = false
): Promise<CustomDomainItem[]> {
  const res = await api.get('/domains', {
    params: { verified_only: verifiedOnly }
  })
  return res.data?.data || []
}

export async function createCustomDomainAction(
  payload: CreateCustomDomainPayload
): Promise<CustomDomainItem> {
  const res = await api.post('/domains', payload)
  return res.data.data
}

export async function verifyCustomDomainAction(
  domainId: number
): Promise<VerifyCustomDomainResult> {
  const res = await api.post(`/domains/${domainId}/verify`)
  return res.data.data
}

export async function updateCustomDomainAction(
  domainId: number,
  payload: UpdateCustomDomainPayload
): Promise<CustomDomainItem> {
  const res = await api.patch(`/domains/${domainId}`, payload)
  return res.data.data
}

export async function deleteCustomDomainAction(
  domainId: number
): Promise<{ archived_links_count: number }> {
  const res = await api.delete(`/domains/${domainId}`)
  return res.data?.data || { archived_links_count: 0 }
}
