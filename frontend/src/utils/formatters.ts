export function maskEmail(email: string | null | undefined): string {
  if (!email) return ''
  const atIndex = email.indexOf('@')
  if (atIndex <= 0) return '***'
  const local = email.slice(0, atIndex)
  const domain = email.slice(atIndex + 1)
  if (local.length <= 2) {
    return `${local[0]}***@${domain}`
  }
  return `${local[0]}***${local[local.length - 1]}@${domain}`
}

export function formatDateTime(isoString: string | null | undefined): string {
  if (!isoString) return '—'
  const dt = new Date(isoString)
  if (Number.isNaN(dt.getTime())) return '—'
  return new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short'
  }).format(dt)
}

export function formatRelativeTime(
  isoString: string | null | undefined,
  nowMs: number = Date.now()
): string {
  if (!isoString) return '—'
  const dt = new Date(isoString)
  const ts = dt.getTime()
  if (Number.isNaN(ts)) return '—'

  const diffSeconds = Math.round((nowMs - ts) / 1000)
  if (Math.abs(diffSeconds) < 45) return 'Just now'

  const rtf = new Intl.RelativeTimeFormat('en', { numeric: 'auto' })
  const absSeconds = Math.abs(diffSeconds)
  const units: Array<[Intl.RelativeTimeFormatUnit, number]> = [
    ['year', 31_536_000],
    ['month', 2_592_000],
    ['day', 86_400],
    ['hour', 3_600],
    ['minute', 60]
  ]

  for (const [unit, secs] of units) {
    if (absSeconds >= secs) {
      const value = Math.round(diffSeconds / secs)
      return rtf.format(-value, unit)
    }
  }
  return 'Just now'
}

export function formatShortDate(isoDate: string): string {
  const parts = isoDate.split('-')
  if (parts.length !== 3) return isoDate
  return `${parts[1]}/${parts[2]}`
}

export function formatNumber(value: number): string {
  return new Intl.NumberFormat('en-US').format(value)
}

export type ComputedLinkStatus = 'active' | 'paused' | 'scheduled' | 'expired' | 'limit_reached'

export function computeLinkStatus(link: {
  is_active: boolean
  activates_at?: string | null
  expires_at: string | null
  max_clicks: number | null
  click_count: number
}): ComputedLinkStatus {
  if (!link.is_active) return 'paused'
  const now = Date.now()
  if (link.activates_at && new Date(link.activates_at).getTime() > now) {
    return 'scheduled'
  }
  if (link.expires_at && new Date(link.expires_at).getTime() <= now) {
    return 'expired'
  }
  if (link.max_clicks !== null && link.click_count >= link.max_clicks) {
    return 'limit_reached'
  }
  return 'active'
}
