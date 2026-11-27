'use client'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  bulkUpdateLinksAction,
  createShortLinkAction,
  deleteUserLinkAction,
  listTagsAction,
  listUserLinksAction,
  updateUserLinkAction
} from '@/api-actions/linkActions'
import type {
  BulkLinksPayload,
  CreateLinkPayload,
  LinkStatusFilter,
  UpdateLinkPayload
} from '@menu/components/links/types/linkTypes'

export function useLinksList(params: {
  limit: number
  offset: number
  search: string
  status: LinkStatusFilter
  tag?: string
}) {
  return useQuery({
    queryKey: ['links', params],
    queryFn: () => listUserLinksAction(params)
  })
}

export function useTagsList(enabled: boolean = true) {
  return useQuery({
    queryKey: ['link-tags'],
    queryFn: () => listTagsAction(),
    enabled
  })
}

export function useLinkMutations() {
  const queryClient = useQueryClient()

  const invalidateAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['links'] }),
      queryClient.invalidateQueries({ queryKey: ['link-tags'] }),
      queryClient.invalidateQueries({ queryKey: ['campaigns'] }),
      queryClient.invalidateQueries({ queryKey: ['analytics-overview'] }),
      queryClient.invalidateQueries({ queryKey: ['link-analytics'] })
    ])
  }

  const createMutation = useMutation({
    mutationFn: (payload: CreateLinkPayload) => createShortLinkAction(payload),
    onSuccess: invalidateAll
  })

  const updateMutation = useMutation({
    mutationFn: ({ linkId, payload }: { linkId: number; payload: UpdateLinkPayload }) =>
      updateUserLinkAction(linkId, payload),
    onSuccess: invalidateAll
  })

  const deleteMutation = useMutation({
    mutationFn: (linkId: number) => deleteUserLinkAction(linkId),
    onSuccess: invalidateAll
  })

  const bulkMutation = useMutation({
    mutationFn: (payload: BulkLinksPayload) => bulkUpdateLinksAction(payload),
    onSuccess: invalidateAll
  })

  return { createMutation, updateMutation, deleteMutation, bulkMutation }
}
