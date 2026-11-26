// Stores non-sensitive public short-link summaries for anonymous visitors only.
// Never used for authentication credentials or session tokens.

const STORAGE_KEY = 'snippulse_recent_guest_links'
const MAX_ITEMS = 10

export interface GuestRecentLink {
  short_code: string
  short_url: string
  original_url: string
  claim_token?: string | null
  created_at: string
}

export function loadGuestRecentLinks(): GuestRecentLink[] {
  if (typeof window === 'undefined') return []
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw) as unknown
    if (!Array.isArray(parsed)) return []
    return parsed.filter(
      (item): item is GuestRecentLink =>
        Boolean(item) &&
        typeof item === 'object' &&
        typeof (item as GuestRecentLink).short_code === 'string' &&
        typeof (item as GuestRecentLink).short_url === 'string'
    )
  } catch {
    return []
  }
}

export function saveGuestRecentLink(link: GuestRecentLink): GuestRecentLink[] {
  const existing = loadGuestRecentLinks().filter(item => item.short_code !== link.short_code)
  const updated = [link, ...existing].slice(0, MAX_ITEMS)
  if (typeof window !== 'undefined') {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(updated))
    } catch {
      // Ignore storage quota / private browsing restrictions.
    }
  }
  return updated
}

export function removeClaimedGuestLinks(claimedCodes: string[]): GuestRecentLink[] {
  const codeSet = new Set(claimedCodes)
  const remaining = loadGuestRecentLinks().filter(item => !codeSet.has(item.short_code))
  if (typeof window !== 'undefined') {
    try {
      if (remaining.length === 0) {
        window.localStorage.removeItem(STORAGE_KEY)
      } else {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(remaining))
      }
    } catch {
      // Ignore storage errors.
    }
  }
  return remaining
}
