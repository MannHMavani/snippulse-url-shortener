'use client'

import { useMemo, useRef, useState } from 'react'

import { Icon } from '@iconify/react/offline'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Chip from '@mui/material/Chip'
import IconButton from '@mui/material/IconButton'
import Popover from '@mui/material/Popover'
import ToggleButton from '@mui/material/ToggleButton'
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import Typography from '@mui/material/Typography'

import {
  buildCalendarCells,
  formatDateRangeLabel,
  formatIsoDateOnly,
  validateCustomDateRange
} from '@/utils/dateTimePicker'
import type { AnalyticsDateFilter } from '@menu/components/analytics/types/analyticsTypes'

interface DateRangeFilterBarProps {
  value: AnalyticsDateFilter
  onChange: (next: AnalyticsDateFilter) => void
  compact?: boolean
}

const WEEKDAYS = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'] as const

export default function DateRangeFilterBar({
  value,
  onChange,
  compact = false
}: DateRangeFilterBarProps) {
  const customBtnRef = useRef<HTMLButtonElement | null>(null)
  const [open, setOpen] = useState(false)

  const todayIso = useMemo(() => formatIsoDateOnly(new Date()), [])
  const [draftStart, setDraftStart] = useState<string>(value.startDate ?? '')
  const [draftEnd, setDraftEnd] = useState<string>(value.endDate ?? '')
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const anchorDate = useMemo(() => new Date(), [])
  const [viewYear, setViewYear] = useState(anchorDate.getFullYear())
  const [viewMonth, setViewMonth] = useState(anchorDate.getMonth())

  const isCustomActive = Boolean(value.startDate && value.endDate)
  const activePreset = isCustomActive ? 'custom' : value.days

  const cells = useMemo(() => buildCalendarCells(viewYear, viewMonth), [viewYear, viewMonth])
  const monthLabel = useMemo(
    () =>
      new Intl.DateTimeFormat('en-US', { month: 'long', year: 'numeric' }).format(
        new Date(viewYear, viewMonth, 1)
      ),
    [viewYear, viewMonth]
  )

  const openPopover = () => {
    const endFallback = todayIso
    const startDt = new Date()
    startDt.setDate(startDt.getDate() - (value.days - 1))
    setDraftStart(value.startDate ?? formatIsoDateOnly(startDt))
    setDraftEnd(value.endDate ?? endFallback)
    setErrorMsg(null)
    const refDt = value.endDate ? new Date(`${value.endDate}T00:00:00`) : new Date()
    if (!Number.isNaN(refDt.getTime())) {
      setViewYear(refDt.getFullYear())
      setViewMonth(refDt.getMonth())
    }
    setOpen(true)
  }

  const handleDayClick = (isoDate: string) => {
    setErrorMsg(null)
    if (!draftStart || (draftStart && draftEnd)) {
      setDraftStart(isoDate)
      setDraftEnd('')
      return
    }
    if (isoDate < draftStart) {
      setDraftEnd(draftStart)
      setDraftStart(isoDate)
    } else {
      setDraftEnd(isoDate)
    }
  }

  const applyCustomRange = () => {
    const validationErr = validateCustomDateRange(draftStart, draftEnd, todayIso)
    if (validationErr) {
      setErrorMsg(validationErr)
      return
    }
    const startMs = new Date(`${draftStart}T00:00:00Z`).getTime()
    const endMs = new Date(`${draftEnd}T00:00:00Z`).getTime()
    const spanDays = Math.floor((endMs - startMs) / 86_400_000) + 1
    onChange({ days: spanDays, startDate: draftStart, endDate: draftEnd })
    setOpen(false)
  }

  const applyShortcutDays = (presetDays: number) => {
    const endDt = new Date()
    const startDt = new Date()
    startDt.setDate(endDt.getDate() - (presetDays - 1))
    setDraftStart(formatIsoDateOnly(startDt))
    setDraftEnd(formatIsoDateOnly(endDt))
    setErrorMsg(null)
  }

  const applyMonthToDate = () => {
    const now = new Date()
    const startOfMonth = new Date(now.getFullYear(), now.getMonth(), 1)
    setDraftStart(formatIsoDateOnly(startOfMonth))
    setDraftEnd(formatIsoDateOnly(now))
    setErrorMsg(null)
  }

  const shiftMonth = (delta: number) => {
    const next = new Date(viewYear, viewMonth + delta, 1)
    setViewYear(next.getFullYear())
    setViewMonth(next.getMonth())
  }

  const customButtonLabel = isCustomActive
    ? formatDateRangeLabel(value.startDate as string, value.endDate as string)
    : compact
      ? 'Custom'
      : 'Custom Range'

  return (
    <Box className='flex flex-wrap items-center gap-2'>
      <ToggleButtonGroup
        size='small'
        exclusive
        value={activePreset}
        onChange={(_, nextVal: number | 'custom' | null) => {
          if (typeof nextVal === 'number') {
            onChange({ days: nextVal })
          }
        }}
        sx={{
          '& .MuiToggleButton-root': {
            px: { xs: 1.1, sm: 1.5 },
            fontSize: { xs: '0.75rem', sm: '0.8125rem' }
          }
        }}
      >
        <ToggleButton value={7}>{compact ? '7D' : '7 Days'}</ToggleButton>
        <ToggleButton value={30}>{compact ? '30D' : '30 Days'}</ToggleButton>
        <ToggleButton value={90}>{compact ? '90D' : '90 Days'}</ToggleButton>
      </ToggleButtonGroup>

      <Button
        ref={customBtnRef}
        type='button'
        size='small'
        variant={isCustomActive ? 'contained' : 'outlined'}
        color={isCustomActive ? 'primary' : 'inherit'}
        onClick={openPopover}
        startIcon={<Icon icon='tabler:calendar-stats' width={16} />}
        data-testid='custom-date-range-trigger'
        sx={{
          height: 36,
          px: 1.5,
          fontWeight: 600,
          borderColor: isCustomActive ? undefined : 'divider',
          textTransform: 'none'
        }}
      >
        {customButtonLabel}
      </Button>

      <Popover
        open={open}
        anchorEl={customBtnRef.current}
        onClose={() => setOpen(false)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
        transformOrigin={{ vertical: 'top', horizontal: 'right' }}
        slotProps={{
          paper: {
            sx: {
              mt: 1,
              width: { xs: 'min(332px, calc(100vw - 24px))', sm: 332 },
              maxWidth: 'calc(100vw - 24px)',
              p: 2,
              borderRadius: 3,
              border: '1px solid',
              borderColor: 'divider',
              bgcolor: 'background.paper',
              boxShadow: theme =>
                theme.palette.mode === 'dark'
                  ? '0 18px 42px rgba(0, 0, 0, 0.58)'
                  : '0 18px 36px rgba(20, 20, 19, 0.14)'
            }
          }
        }}
      >
        <Box className='flex flex-col gap-3'>
          <Box className='flex flex-wrap gap-1.5'>
            {[
              { label: 'Last 7d', onClick: () => applyShortcutDays(7) },
              { label: 'Last 30d', onClick: () => applyShortcutDays(30) },
              { label: 'Last 90d', onClick: () => applyShortcutDays(90) },
              { label: 'Month to Date', onClick: applyMonthToDate }
            ].map(item => (
              <Chip
                key={item.label}
                size='small'
                variant='outlined'
                clickable
                label={item.label}
                onClick={item.onClick}
                sx={{ fontSize: '0.72rem', fontWeight: 600 }}
              />
            ))}
          </Box>

          <Box className='flex items-center justify-between'>
            <Typography variant='subtitle2' fontWeight={700}>
              {monthLabel}
            </Typography>
            <Box className='flex items-center gap-0.5'>
              <IconButton size='small' aria-label='Previous month' onClick={() => shiftMonth(-1)}>
                <Icon icon='tabler:chevron-left' width={16} />
              </IconButton>
              <IconButton size='small' aria-label='Next month' onClick={() => shiftMonth(1)}>
                <Icon icon='tabler:chevron-right' width={16} />
              </IconButton>
            </Box>
          </Box>

          <Box>
            <Box className='mb-1 grid grid-cols-7 text-center'>
              {WEEKDAYS.map(wd => (
                <Typography
                  key={wd}
                  variant='caption'
                  color='text.secondary'
                  fontWeight={600}
                  className='py-1'
                >
                  {wd}
                </Typography>
              ))}
            </Box>
            <Box className='grid grid-cols-7 gap-0.5'>
              {cells.map(cell => {
                const isFuture = cell.isoDate > todayIso
                const isStart = draftStart === cell.isoDate
                const isEnd = draftEnd === cell.isoDate
                const inRange =
                  Boolean(draftStart && draftEnd) &&
                  cell.isoDate > draftStart &&
                  cell.isoDate < draftEnd
                const isEndpoint = isStart || isEnd
                const isToday = cell.isoDate === todayIso

                return (
                  <Button
                    key={cell.isoDate}
                    type='button'
                    size='small'
                    disabled={isFuture}
                    onClick={() => handleDayClick(cell.isoDate)}
                    sx={{
                      minWidth: 0,
                      height: 32,
                      p: 0,
                      borderRadius: isEndpoint ? 2 : inRange ? 0.75 : 2,
                      fontVariantNumeric: 'tabular-nums',
                      fontSize: '0.78rem',
                      fontWeight: isEndpoint || isToday ? 700 : 500,
                      bgcolor: isEndpoint
                        ? 'primary.main'
                        : inRange
                          ? 'action.selected'
                          : 'transparent',
                      color: isEndpoint
                        ? 'primary.contrastText'
                        : cell.inMonth
                          ? 'text.primary'
                          : 'text.secondary',
                      opacity: cell.inMonth ? 1 : 0.45,
                      border: isToday && !isEndpoint ? '1px solid' : 'none',
                      borderColor: isToday && !isEndpoint ? 'primary.main' : 'transparent',
                      '&:hover': {
                        bgcolor: isEndpoint ? 'primary.dark' : 'action.hover'
                      }
                    }}
                  >
                    {cell.dayOfMonth}
                  </Button>
                )
              })}
            </Box>
          </Box>

          <Box
            className='flex items-center justify-between rounded-lg px-2.5 py-1.5 text-xs'
            sx={{ bgcolor: 'action.hover' }}
          >
            <Typography variant='caption' color='text.secondary' fontWeight={600}>
              {draftStart && draftEnd
                ? formatDateRangeLabel(draftStart, draftEnd)
                : draftStart
                  ? `${draftStart} → Select end date`
                  : 'Select start date'}
            </Typography>
          </Box>

          {errorMsg && (
            <Typography variant='caption' color='error.main' fontWeight={600}>
              {errorMsg}
            </Typography>
          )}

          <Box className='flex items-center justify-between pt-1'>
            <Button
              type='button'
              size='small'
              color='inherit'
              onClick={() => {
                onChange({ days: 30 })
                setOpen(false)
              }}
            >
              Reset (30d)
            </Button>
            <Button
              type='button'
              size='small'
              variant='contained'
              onClick={applyCustomRange}
              disabled={!draftStart || !draftEnd}
            >
              Apply Range
            </Button>
          </Box>
        </Box>
      </Popover>
    </Box>
  )
}
