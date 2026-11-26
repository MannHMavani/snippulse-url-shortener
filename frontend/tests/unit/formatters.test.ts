import { describe, expect, it } from 'vitest'

import {
  buildCalendarCells,
  computeCountdownParts,
  formatDateRangeLabel,
  formatDisplayDateTime,
  formatLocalDateTimeValue,
  parseLocalDateTime,
  validateCustomDateRange
} from '@/utils/dateTimePicker'
import { computeLinkStatus, formatRelativeTime, maskEmail } from '@/utils/formatters'
import { evaluatePasswordStrength } from '@/utils/passwordStrength'

describe('formatters', () => {
  it('masks email PII cleanly for UI display', () => {
    expect(maskEmail('alice@example.com')).toBe('a***e@example.com')
    expect(maskEmail('ab@example.com')).toBe('a***@example.com')
    expect(maskEmail('')).toBe('')
  })

  it('computes active, paused, scheduled, expired, and limit_reached statuses', () => {
    const future = new Date(Date.now() + 3600_000).toISOString()
    const past = new Date(Date.now() - 3600_000).toISOString()

    expect(
      computeLinkStatus({ is_active: false, expires_at: null, max_clicks: null, click_count: 0 })
    ).toBe('paused')
    expect(
      computeLinkStatus({
        is_active: true,
        activates_at: future,
        expires_at: null,
        max_clicks: null,
        click_count: 0
      })
    ).toBe('scheduled')
    expect(
      computeLinkStatus({ is_active: true, expires_at: past, max_clicks: null, click_count: 0 })
    ).toBe('expired')
    expect(
      computeLinkStatus({ is_active: true, expires_at: null, max_clicks: 5, click_count: 5 })
    ).toBe('limit_reached')
    expect(
      computeLinkStatus({ is_active: true, expires_at: future, max_clicks: 5, click_count: 2 })
    ).toBe('active')
  })

  it('formats relative timestamps concisely across scales', () => {
    const now = new Date('2026-11-25T12:00:00Z').getTime()
    expect(formatRelativeTime('2026-11-25T11:59:45Z', now)).toBe('Just now')
    expect(formatRelativeTime('2026-11-25T11:55:00Z', now)).toContain('5 minutes ago')
    expect(formatRelativeTime('2026-11-25T10:00:00Z', now)).toContain('2 hours ago')
    expect(formatRelativeTime('invalid-date', now)).toBe('—')
  })

  it('evaluates password strength levels accurately', () => {
    expect(evaluatePasswordStrength('short').score).toBe(0)
    expect(evaluatePasswordStrength('abcdefghij').label).toBe('Weak')
    expect(evaluatePasswordStrength('abcdef123456').label).toBe('Fair')
    expect(evaluatePasswordStrength('CorrectHorse123!').label).toBe('Strong')
  })

  it('formats and parses local date-time picker values cleanly', () => {
    const dt = parseLocalDateTime('2026-11-25T14:30')
    expect(dt).not.toBeNull()
    expect(formatLocalDateTimeValue(dt as Date)).toBe('2026-11-25T14:30')
    expect(formatDisplayDateTime('2026-11-25T14:30')).toContain('Nov 25, 2026')
    expect(buildCalendarCells(2026, 10)).toHaveLength(42)

    const now = new Date('2026-11-25T12:00:00Z').getTime()
    const parts = computeCountdownParts('2026-11-26T13:02:05Z', now)
    expect(parts).toEqual({
      totalSeconds: 90_125,
      days: 1,
      hours: 1,
      minutes: 2,
      seconds: 5,
      isReady: false
    })
    expect(computeCountdownParts('2026-11-25T11:59:00Z', now)?.isReady).toBe(true)
  })

  it('validates custom analytics date ranges and formats range labels', () => {
    const today = '2026-11-25'
    expect(validateCustomDateRange('2026-11-18', '2026-11-25', today)).toBeNull()
    expect(validateCustomDateRange('2026-11-26', '2026-11-27', today)).toContain('future')
    expect(validateCustomDateRange('2026-11-25', '2026-11-20', today)).toContain('on or before')
    expect(validateCustomDateRange('2025-01-01', '2026-11-25', today)).toContain('365')
    expect(validateCustomDateRange('', '2026-11-25', today)).toContain('both')

    expect(formatDateRangeLabel('2026-11-18', '2026-11-25')).toBe('Nov 18 – Nov 25, 2026')
    expect(formatDateRangeLabel('2026-11-25', '2026-11-25')).toBe('Nov 25, 2026')
  })
})
