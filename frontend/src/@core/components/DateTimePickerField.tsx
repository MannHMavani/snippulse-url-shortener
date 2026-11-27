'use client'

import { useEffect, useMemo, useRef, useState } from 'react'

import { Icon } from '@iconify/react/offline'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Chip from '@mui/material/Chip'
import IconButton from '@mui/material/IconButton'
import InputAdornment from '@mui/material/InputAdornment'
import MenuItem from '@mui/material/MenuItem'
import Popover from '@mui/material/Popover'
import Select from '@mui/material/Select'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'

import {
  buildCalendarCells,
  formatDisplayDateTime,
  formatIsoDateOnly,
  formatLocalDateTimeValue,
  parseLocalDateTime
} from '@/utils/dateTimePicker'

interface DateTimePickerFieldProps {
  label: string
  value: string
  onChange: (nextValue: string) => void
  disablePast?: boolean
  placeholder?: string
}

const WEEKDAYS = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'] as const
const HOURS_12 = Array.from({ length: 12 }, (_, idx) => idx + 1)
const MINUTES = Array.from({ length: 60 }, (_, idx) => String(idx).padStart(2, '0'))
const TIME_MENU_PROPS = { PaperProps: { sx: { maxHeight: 240 } } }

const QUICK_PRESETS = [
  {
    label: '+1h',
    getDate: () => {
      const dt = new Date()
      dt.setHours(dt.getHours() + 1, 0, 0, 0)
      return dt
    }
  },
  {
    label: 'Tomorrow 9 AM',
    getDate: () => {
      const dt = new Date()
      dt.setDate(dt.getDate() + 1)
      dt.setHours(9, 0, 0, 0)
      return dt
    }
  },
  {
    label: '+7 Days',
    getDate: () => {
      const dt = new Date()
      dt.setDate(dt.getDate() + 7)
      dt.setHours(23, 55, 0, 0)
      return dt
    }
  },
  {
    label: '+30 Days',
    getDate: () => {
      const dt = new Date()
      dt.setDate(dt.getDate() + 30)
      dt.setHours(23, 55, 0, 0)
      return dt
    }
  }
] as const

export default function DateTimePickerField({
  label,
  value,
  onChange,
  disablePast = false,
  placeholder = 'Select date & time'
}: DateTimePickerFieldProps) {
  const anchorRef = useRef<HTMLDivElement | null>(null)
  const [open, setOpen] = useState(false)

  const parsedValue = useMemo(() => parseLocalDateTime(value), [value])
  const todayIso = useMemo(() => formatIsoDateOnly(new Date()), [])

  const initialAnchorDate = parsedValue ?? new Date()
  const [viewYear, setViewYear] = useState(initialAnchorDate.getFullYear())
  const [viewMonth, setViewMonth] = useState(initialAnchorDate.getMonth())

  useEffect(() => {
    if (!open) return
    const refDate = parseLocalDateTime(value) ?? new Date()
    setViewYear(refDate.getFullYear())
    setViewMonth(refDate.getMonth())
  }, [open, value])

  const selectedDate = parsedValue ?? new Date(new Date().setHours(12, 0, 0, 0))
  const selectedIso = parsedValue ? formatIsoDateOnly(parsedValue) : null

  const hours24 = selectedDate.getHours()
  const period: 'AM' | 'PM' = hours24 >= 12 ? 'PM' : 'AM'
  const hour12 = hours24 % 12 === 0 ? 12 : hours24 % 12
  const minuteStr = String(selectedDate.getMinutes()).padStart(2, '0')

  const cells = useMemo(() => buildCalendarCells(viewYear, viewMonth), [viewYear, viewMonth])
  const monthLabel = useMemo(
    () =>
      new Intl.DateTimeFormat('en-US', { month: 'long', year: 'numeric' }).format(
        new Date(viewYear, viewMonth, 1)
      ),
    [viewYear, viewMonth]
  )

  const applyTimeParts = (base: Date, nextHour12: number, nextMinute: number, nextPeriod: 'AM' | 'PM') => {
    let h24 = nextHour12 % 12
    if (nextPeriod === 'PM') h24 += 12
    const updated = new Date(base.getFullYear(), base.getMonth(), base.getDate(), h24, nextMinute, 0, 0)
    onChange(formatLocalDateTimeValue(updated))
  }

  const handleSelectDay = (dayDate: Date) => {
    const base = parsedValue ?? new Date(new Date().setHours(12, 0, 0, 0))
    const next = new Date(
      dayDate.getFullYear(),
      dayDate.getMonth(),
      dayDate.getDate(),
      base.getHours(),
      base.getMinutes(),
      0,
      0
    )
    onChange(formatLocalDateTimeValue(next))
  }

  const shiftMonth = (delta: number) => {
    const next = new Date(viewYear, viewMonth + delta, 1)
    setViewYear(next.getFullYear())
    setViewMonth(next.getMonth())
  }

  const displayText = formatDisplayDateTime(value)

  return (
    <>
      <TextField
        ref={anchorRef}
        fullWidth
        label={label}
        value={displayText}
        placeholder={placeholder}
        onClick={() => setOpen(true)}
        InputLabelProps={{ shrink: true }}
        inputProps={{
          readOnly: true,
          'aria-label': label,
          style: { cursor: 'pointer' }
        }}
        InputProps={{
          endAdornment: (
            <InputAdornment position='end'>
              {value && (
                <IconButton
                  size='small'
                  aria-label={`Clear ${label}`}
                  onClick={e => {
                    e.stopPropagation()
                    onChange('')
                  }}
                  sx={{ mr: 0.25 }}
                >
                  <Icon icon='tabler:x' width={15} />
                </IconButton>
              )}
              <IconButton
                size='small'
                aria-label={`Open ${label} picker`}
                onClick={e => {
                  e.stopPropagation()
                  setOpen(true)
                }}
                edge='end'
              >
                <Icon icon='tabler:calendar-event' width={18} />
              </IconButton>
            </InputAdornment>
          )
        }}
      />

      <Popover
        open={open}
        anchorEl={anchorRef.current}
        onClose={() => setOpen(false)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'left' }}
        transformOrigin={{ vertical: 'top', horizontal: 'left' }}
        slotProps={{
          paper: {
            sx: {
              mt: 1,
              width: { xs: 'min(320px, calc(100vw - 24px))', sm: 320 },
              maxWidth: 'calc(100vw - 24px)',
              p: 2,
              borderRadius: 3,
              border: '1px solid',
              borderColor: 'divider',
              bgcolor: 'background.paper',
              boxShadow: theme =>
                theme.palette.mode === 'dark'
                  ? '0 16px 40px rgba(0, 0, 0, 0.55)'
                  : '0 16px 36px rgba(20, 20, 19, 0.12)'
            }
          }
        }}
      >
        <Box className='flex flex-col gap-3'>
          {/* Quick Presets */}
          <Box className='flex flex-wrap gap-1.5'>
            {QUICK_PRESETS.map(preset => (
              <Chip
                key={preset.label}
                size='small'
                variant='outlined'
                clickable
                label={preset.label}
                onClick={() => {
                  const dt = preset.getDate()
                  onChange(formatLocalDateTimeValue(dt))
                  setViewYear(dt.getFullYear())
                  setViewMonth(dt.getMonth())
                }}
                sx={{ fontSize: '0.72rem', fontWeight: 600 }}
              />
            ))}
          </Box>

          {/* Month Header */}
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

          {/* Weekday Headers & Days Grid */}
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
                const isSelected = selectedIso === cell.isoDate
                const isToday = cell.isoDate === todayIso
                const isPast = disablePast && cell.isoDate < todayIso
                return (
                  <Button
                    key={cell.isoDate}
                    type='button'
                    size='small'
                    disabled={isPast}
                    onClick={() => handleSelectDay(cell.date)}
                    sx={{
                      minWidth: 0,
                      height: 34,
                      p: 0,
                      borderRadius: 2,
                      fontVariantNumeric: 'tabular-nums',
                      fontSize: '0.8rem',
                      fontWeight: isSelected || isToday ? 700 : 500,
                      bgcolor: isSelected ? 'primary.main' : 'transparent',
                      color: isSelected
                        ? 'primary.contrastText'
                        : cell.inMonth
                          ? 'text.primary'
                          : 'text.secondary',
                      opacity: cell.inMonth ? 1 : 0.45,
                      border: isToday && !isSelected ? '1px solid' : 'none',
                      borderColor: isToday && !isSelected ? 'primary.main' : 'transparent',
                      '&:hover': {
                        bgcolor: isSelected ? 'primary.dark' : 'action.hover'
                      }
                    }}
                  >
                    {cell.dayOfMonth}
                  </Button>
                )
              })}
            </Box>
          </Box>

          {/* Time Picker Strip */}
          <Box
            className='flex flex-wrap items-center justify-between gap-2 pt-2.5'
            sx={{ borderTop: '1px solid', borderColor: 'divider' }}
          >
            <Box className='flex items-center gap-1 text-xs'>
              <Icon icon='tabler:clock' width={16} />
              <Typography variant='caption' color='text.secondary' fontWeight={600}>
                Time
              </Typography>
            </Box>

            <Box className='flex items-center gap-1.5'>
              <Select
                size='small'
                value={hour12}
                aria-label='Hour'
                MenuProps={TIME_MENU_PROPS}
                onChange={e =>
                  applyTimeParts(
                    selectedDate,
                    Number(e.target.value),
                    selectedDate.getMinutes(),
                    period
                  )
                }
                sx={{ minWidth: 62, height: 32, fontSize: '0.8rem' }}
              >
                {HOURS_12.map(h => (
                  <MenuItem key={h} value={h}>
                    {String(h).padStart(2, '0')}
                  </MenuItem>
                ))}
              </Select>
              <Typography variant='body2' fontWeight={700}>
                :
              </Typography>
              <Select
                size='small'
                value={minuteStr}
                aria-label='Minute'
                MenuProps={TIME_MENU_PROPS}
                onChange={e =>
                  applyTimeParts(selectedDate, hour12, Number(e.target.value), period)
                }
                sx={{ minWidth: 62, height: 32, fontSize: '0.8rem' }}
              >
                {MINUTES.map(m => (
                  <MenuItem key={m} value={m}>
                    {m}
                  </MenuItem>
                ))}
              </Select>
              <Button
                type='button'
                size='small'
                variant='outlined'
                onClick={() =>
                  applyTimeParts(
                    selectedDate,
                    hour12,
                    selectedDate.getMinutes(),
                    period === 'AM' ? 'PM' : 'AM'
                  )
                }
                sx={{ minWidth: 46, height: 32, px: 1, fontWeight: 700, fontSize: '0.75rem' }}
              >
                {period}
              </Button>
            </Box>
          </Box>

          {/* Footer Actions */}
          <Box className='flex items-center justify-between pt-1'>
            <Button
              type='button'
              size='small'
              color='inherit'
              onClick={() => {
                onChange('')
                setOpen(false)
              }}
            >
              Clear
            </Button>
            <Button
              type='button'
              size='small'
              variant='contained'
              onClick={() => {
                if (!parsedValue) {
                  onChange(formatLocalDateTimeValue(selectedDate))
                }
                setOpen(false)
              }}
            >
              Done
            </Button>
          </Box>
        </Box>
      </Popover>
    </>
  )
}
