import { describe, expect, it } from 'vitest'

import { appendUtmParams, isSafeHttpUrl, truncateDisplayUrl, validateClientUrl } from '@/utils/urlUtils'

describe('urlUtils', () => {
  it('allows only http and https protocols', () => {
    expect(isSafeHttpUrl('https://example.com/path')).toBe(true)
    expect(isSafeHttpUrl('http://example.com')).toBe(true)
    expect(isSafeHttpUrl('javascript:alert(1)')).toBe(false)
    expect(isSafeHttpUrl('data:text/html,<script>alert(1)</script>')).toBe(false)
    expect(isSafeHttpUrl('file:///etc/passwd')).toBe(false)
    expect(isSafeHttpUrl('')).toBe(false)
  })

  it('validates client URL length and format', () => {
    expect(validateClientUrl('')).toBe('Please enter a URL to shorten.')
    expect(validateClientUrl('ftp://example.com')).toContain('http:// or https://')
    expect(validateClientUrl(`https://example.com/${'a'.repeat(2050)}`)).toContain('2048')
    expect(validateClientUrl('https://example.com/ok')).toBeNull()
  })

  it('appends UTM parameters without clobbering existing query strings', () => {
    const out = appendUtmParams('https://example.com/page?ref=home', {
      utm_source: 'newsletter',
      utm_medium: 'email',
      utm_campaign: 'spring'
    })
    const parsed = new URL(out)
    expect(parsed.searchParams.get('ref')).toBe('home')
    expect(parsed.searchParams.get('utm_source')).toBe('newsletter')
    expect(parsed.searchParams.get('utm_medium')).toBe('email')
    expect(parsed.searchParams.get('utm_campaign')).toBe('spring')
  })

  it('truncates long URLs safely', () => {
    expect(truncateDisplayUrl('https://example.com', 50)).toBe('https://example.com')
    expect(truncateDisplayUrl('https://example.com/' + 'x'.repeat(50), 20)).toHaveLength(20)
  })
})
