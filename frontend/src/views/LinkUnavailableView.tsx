'use client'

import { useEffect, useMemo, useRef, useState } from 'react'

import Link from 'next/link'
import { useSearchParams } from 'next/navigation'

import { Icon } from '@iconify/react/offline'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import Typography from '@mui/material/Typography'

import ThemeSwitcher from '@components/layout/ThemeSwitcher'
import { computeCountdownParts } from '@/utils/dateTimePicker'
import { formatDateTime } from '@/utils/formatters'

interface ReasonConfig {
  title: string
  description: string
  icon: string
  color: string
}

const REASONS: Record<string, ReasonConfig> = {
  paused: {
    title: 'Link Paused',
    description: 'This short link is currently paused by its owner and cannot be accessed.',
    icon: 'tabler:player-pause',
    color: 'text-[var(--badge-amber-fg)] bg-[var(--badge-amber-bg)]'
  },
  scheduled: {
    title: 'Link Scheduled',
    description: 'This short link has not reached its scheduled start time yet.',
    icon: 'tabler:calendar-time',
    color: 'text-[var(--badge-sky-fg)] bg-[var(--badge-sky-bg)]'
  },
  expired: {
    title: 'Link Expired',
    description: 'The scheduled availability period for this link has ended.',
    icon: 'tabler:clock-off',
    color: 'text-[var(--badge-rose-fg)] bg-[var(--badge-rose-bg)]'
  },
  limit_reached: {
    title: 'Click Limit Reached',
    description: 'This promotional link has reached its maximum permitted click count.',
    icon: 'tabler:barrier-block',
    color: 'text-[var(--badge-orange-fg)] bg-[var(--badge-orange-bg)]'
  },
  not_found: {
    title: 'Link Not Found',
    description: 'The short link you followed does not exist or was deleted.',
    icon: 'tabler:zoom-question',
    color: 'text-[var(--badge-neutral-fg)] bg-[var(--badge-neutral-bg)]'
  }
}

const SAFE_SHORT_CODE = /^[a-zA-Z0-9_-]{1,64}$/
const pad2 = (n: number) => String(n).padStart(2, '0')

export default function LinkUnavailableView() {
  const searchParams = useSearchParams()
  const rawReason = searchParams.get('reason') || 'not_found'
  const scheduledAt = searchParams.get('at')
  const rawCode = searchParams.get('code')
  const safeCode = rawCode && SAFE_SHORT_CODE.test(rawCode) ? rawCode : null
  const config = REASONS[rawReason] || REASONS.not_found

  const [nowMs, setNowMs] = useState<number>(() => Date.now())
  const wasWaitingRef = useRef(false)
  const redirectedRef = useRef(false)

  const countdown = useMemo(
    () => (rawReason === 'scheduled' ? computeCountdownParts(scheduledAt, nowMs) : null),
    [rawReason, scheduledAt, nowMs]
  )

  useEffect(() => {
    if (rawReason !== 'scheduled' || !scheduledAt) return
    const initial = computeCountdownParts(scheduledAt, Date.now())
    if (!initial) return
    if (!initial.isReady) {
      wasWaitingRef.current = true
    }

    const interval = setInterval(() => {
      setNowMs(Date.now())
    }, 1000)
    return () => clearInterval(interval)
  }, [rawReason, scheduledAt])

  useEffect(() => {
    if (
      rawReason === 'scheduled' &&
      countdown?.isReady &&
      wasWaitingRef.current &&
      safeCode &&
      !redirectedRef.current
    ) {
      redirectedRef.current = true
      window.location.assign(`/${encodeURIComponent(safeCode)}`)
    }
  }, [rawReason, countdown?.isReady, safeCode])

  const countdownUnits = countdown
    ? [
        { label: 'Days', value: pad2(countdown.days) },
        { label: 'Hours', value: pad2(countdown.hours) },
        { label: 'Mins', value: pad2(countdown.minutes) },
        { label: 'Secs', value: pad2(countdown.seconds) }
      ]
    : []

  return (
    <Box
      sx={{
        position: 'relative',
        display: 'flex',
        minHeight: '100vh',
        width: '100%',
        alignItems: 'center',
        justifyContent: 'center',
        px: 2,
        pt: { xs: 9, sm: 4 },
        pb: 4,
        bgcolor: 'background.default',
        color: 'text.primary'
      }}
    >
      <Box sx={{ position: 'absolute', top: 16, right: 16 }}>
        <ThemeSwitcher />
      </Box>

      <Card sx={{ width: '100%', maxWidth: 460, textAlign: 'center' }}>
        <CardContent className='flex flex-col items-center gap-4 p-7 sm:p-8'>
          <Box className={`flex h-16 w-16 items-center justify-center rounded-2xl ${config.color}`}>
            <Icon icon={config.icon} width={36} />
          </Box>

          <Typography variant='h5' fontWeight={800} className='editorial-serif'>
            {countdown?.isReady ? 'Link Is Now Live' : config.title}
          </Typography>

          <Typography variant='body2' color='text.secondary'>
            {countdown?.isReady
              ? 'The scheduled launch time has arrived. You can open the destination now.'
              : config.description}
          </Typography>

          {countdown && (
            <Box className='w-full' data-testid='scheduled-countdown'>
              <Box className='grid grid-cols-2 gap-2 sm:grid-cols-4'>
                {countdownUnits.map(unit => (
                  <Box
                    key={unit.label}
                    className='flex flex-col items-center rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-2 py-2.5'
                  >
                    <Typography
                      variant='h5'
                      fontWeight={800}
                      className='tabular-nums'
                      color='text.primary'
                    >
                      {unit.value}
                    </Typography>
                    <Typography
                      variant='caption'
                      color='text.secondary'
                      sx={{ fontSize: '0.68rem', letterSpacing: '0.06em', textTransform: 'uppercase' }}
                    >
                      {unit.label}
                    </Typography>
                  </Box>
                ))}
              </Box>
              {scheduledAt && (
                <Typography variant='caption' color='text.secondary' className='mt-2.5 block'>
                  Unlocks {formatDateTime(scheduledAt)}
                </Typography>
              )}
            </Box>
          )}

          <Box className='mt-1 flex flex-wrap items-center justify-center gap-2'>
            {countdown?.isReady && safeCode && (
              <Button
                component='a'
                href={`/${encodeURIComponent(safeCode)}`}
                variant='contained'
                startIcon={<Icon icon='tabler:external-link' width={18} />}
              >
                Open Link Now
              </Button>
            )}
            <Button
              component={Link}
              href='/'
              variant={countdown?.isReady && safeCode ? 'outlined' : 'contained'}
              startIcon={<Icon icon='tabler:home' width={18} />}
            >
              Go to Homepage
            </Button>
          </Box>
        </CardContent>
      </Card>
    </Box>
  )
}
