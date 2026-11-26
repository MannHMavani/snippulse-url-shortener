export function isSafeHttpUrl(rawUrl: string | null | undefined): boolean {
  if (!rawUrl) return false
  try {
    const parsed = new URL(rawUrl.trim())
    return parsed.protocol === 'http:' || parsed.protocol === 'https:'
  } catch {
    return false
  }
}

export function validateClientUrl(rawUrl: string): string | null {
  const trimmed = rawUrl.trim()
  if (!trimmed) {
    return 'Please enter a URL to shorten.'
  }
  if (trimmed.length > 2048) {
    return 'URL must not exceed 2048 characters.'
  }
  if (!isSafeHttpUrl(trimmed)) {
    return 'Please enter a valid URL starting with http:// or https://.'
  }
  return null
}

export function truncateDisplayUrl(rawUrl: string, maxLength = 56): string {
  if (rawUrl.length <= maxLength) return rawUrl
  return `${rawUrl.slice(0, maxLength - 1)}…`
}

export interface UtmParamsInput {
  utm_source?: string
  utm_medium?: string
  utm_campaign?: string
  utm_content?: string
}

export function appendUtmParams(rawUrl: string, utm: UtmParamsInput): string {
  if (!isSafeHttpUrl(rawUrl)) return rawUrl.trim()
  const parsed = new URL(rawUrl.trim())
  const entries: Array<[keyof UtmParamsInput, string | undefined]> = [
    ['utm_source', utm.utm_source],
    ['utm_medium', utm.utm_medium],
    ['utm_campaign', utm.utm_campaign],
    ['utm_content', utm.utm_content]
  ]
  for (const [key, val] of entries) {
    const cleaned = val?.trim()
    if (cleaned) {
      parsed.searchParams.set(key, cleaned)
    }
  }
  return parsed.toString()
}
