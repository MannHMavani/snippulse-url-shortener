import { AxiosError } from 'axios'
import { describe, expect, it } from 'vitest'

import { extractApiErrorMessage } from '@/api/api'
import { loadGuestRecentLinks, removeClaimedGuestLinks, saveGuestRecentLink } from '@/utils/guestLinks'

describe('api & guestLinks', () => {
  it('masks 5xx backend errors so internal details never leak', () => {
    const err = new AxiosError('Server failed', '500', undefined, undefined, {
      status: 500,
      statusText: 'Internal Server Error',
      headers: {},
      config: {} as never,
      data: { message: 'SELECT * FROM users leaked sql' }
    })
    expect(extractApiErrorMessage(err)).toBe(
      'An unexpected server error occurred. Please try again later.'
    )
  })

  it('returns safe validation error messages for 4xx responses', () => {
    const err = new AxiosError('Bad request', '400', undefined, undefined, {
      status: 400,
      statusText: 'Bad Request',
      headers: {},
      config: {} as never,
      data: { message: 'Custom alias is already in use.' }
    })
    expect(extractApiErrorMessage(err)).toBe('Custom alias is already in use.')
  })

  it('persists and removes guest recent links without auth tokens', () => {
    window.localStorage.clear()
    saveGuestRecentLink({
      short_code: 'abc1234',
      short_url: 'http://127.0.0.1:3000/abc1234',
      original_url: 'https://example.com',
      claim_token: 'claim-secret-123',
      created_at: new Date().toISOString()
    })
    expect(loadGuestRecentLinks()).toHaveLength(1)
    removeClaimedGuestLinks(['abc1234'])
    expect(loadGuestRecentLinks()).toHaveLength(0)
  })
})
