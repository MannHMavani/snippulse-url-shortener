export interface CalendarCell {
  date: Date
  dayOfMonth: number
  inMonth: boolean
  isoDate: string
}

const pad2 = (n: number) => String(n).padStart(2, '0')

export function formatIsoDateOnly(dt: Date): string {
  return `${dt.getFullYear()}-${pad2(dt.getMonth() + 1)}-${pad2(dt.getDate())}`
}

export function formatLocalDateTimeValue(dt: Date): string {
  return `${formatIsoDateOnly(dt)}T${pad2(dt.getHours())}:${pad2(dt.getMinutes())}`
}

export function parseLocalDateTime(value: string): Date | null {
  if (!value) return null
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(value.trim())
  if (!match) {
    const fallback = new Date(value)
    return Number.isNaN(fallback.getTime()) ? null : fallback
  }
  const year = Number(match[1])
  const month = Number(match[2]) - 1
  const day = Number(match[3])
  const hour = Number(match[4])
  const minute = Number(match[5])
  const dt = new Date(year, month, day, hour, minute, 0, 0)
  return Number.isNaN(dt.getTime()) ? null : dt
}

export function formatDisplayDateTime(value: string): string {
  const dt = parseLocalDateTime(value)
  if (!dt) return ''
  const datePart = new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric'
  }).format(dt)
  const timePart = new Intl.DateTimeFormat('en-US', {
    hour: 'numeric',
    minute: '2-digit'
  }).format(dt)
  return `${datePart} · ${timePart}`
}

export function buildCalendarCells(year: number, monthIndex: number): CalendarCell[] {
  const firstOfMonth = new Date(year, monthIndex, 1)
  const startDayOfWeek = firstOfMonth.getDay()
  const gridStart = new Date(year, monthIndex, 1 - startDayOfWeek)

  const cells: CalendarCell[] = []
  for (let i = 0; i < 42; i++) {
    const cellDate = new Date(
      gridStart.getFullYear(),
      gridStart.getMonth(),
      gridStart.getDate() + i
    )
    cells.push({
      date: cellDate,
      dayOfMonth: cellDate.getDate(),
      inMonth: cellDate.getMonth() === monthIndex,
      isoDate: formatIsoDateOnly(cellDate)
    })
  }
  return cells
}

export interface CountdownParts {
  totalSeconds: number
  days: number
  hours: number
  minutes: number
  seconds: number
  isReady: boolean
}

export function computeCountdownParts(
  targetIso: string | null | undefined,
  nowMs: number = Date.now()
): CountdownParts | null {
  if (!targetIso) return null
  const targetMs = new Date(targetIso).getTime()
  if (Number.isNaN(targetMs)) return null

  const diffSeconds = Math.max(0, Math.ceil((targetMs - nowMs) / 1000))
  const days = Math.floor(diffSeconds / 86_400)
  const hours = Math.floor((diffSeconds % 86_400) / 3_600)
  const minutes = Math.floor((diffSeconds % 3_600) / 60)
  const seconds = diffSeconds % 60

  return {
    totalSeconds: diffSeconds,
    days,
    hours,
    minutes,
    seconds,
    isReady: diffSeconds === 0
  }
}

export const MAX_ANALYTICS_RANGE_DAYS = 365

export function validateCustomDateRange(
  startIso: string,
  endIso: string,
  todayIso: string = formatIsoDateOnly(new Date())
): string | null {
  if (!startIso || !endIso) {
    return 'Select both start and end dates.'
  }
  if (startIso > todayIso) {
    return 'Start date cannot be in the future.'
  }
  if (startIso > endIso) {
    return 'Start date must be on or before end date.'
  }
  const startMs = new Date(`${startIso}T00:00:00Z`).getTime()
  const endMs = new Date(`${endIso}T00:00:00Z`).getTime()
  const spanDays = Math.floor((endMs - startMs) / 86_400_000) + 1
  if (spanDays > MAX_ANALYTICS_RANGE_DAYS) {
    return `Custom range cannot exceed ${MAX_ANALYTICS_RANGE_DAYS} days.`
  }
  return null
}

export function formatDateRangeLabel(startIso: string, endIso: string): string {
  const startDt = new Date(`${startIso}T00:00:00`)
  const endDt = new Date(`${endIso}T00:00:00`)
  if (Number.isNaN(startDt.getTime()) || Number.isNaN(endDt.getTime())) {
    return `${startIso} – ${endIso}`
  }
  const sameYear = startDt.getFullYear() === endDt.getFullYear()
  const fmtStart = new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    ...(sameYear ? {} : { year: 'numeric' })
  }).format(startDt)
  const fmtEnd = new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric'
  }).format(endDt)
  return startIso === endIso ? fmtEnd : `${fmtStart} – ${fmtEnd}`
}
