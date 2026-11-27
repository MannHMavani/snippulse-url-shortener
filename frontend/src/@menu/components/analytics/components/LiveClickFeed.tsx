'use client'

import { useEffect, useRef } from 'react'

import Link from 'next/link'

import { Icon } from '@iconify/react/offline'
import Box from '@mui/material/Box'
import Chip from '@mui/material/Chip'
import IconButton from '@mui/material/IconButton'
import Tooltip from '@mui/material/Tooltip'
import Typography from '@mui/material/Typography'

import { formatRelativeTime } from '@/utils/formatters'
import { COUNTRY_BY_ISO2 } from '@menu/components/analytics/data/worldMapData'
import { buildLiveEventKey } from '@menu/components/analytics/hooks/useLiveClickStream'
import type { LiveClickEvent } from '@menu/components/analytics/types/analyticsTypes'

interface LiveClickFeedProps {
  clicks: LiveClickEvent[]
  selectedCountry: string | null
  highlightedEventKey?: string | null
  onClear?: () => void
  maxHeight?: number
}

const DEVICE_ICON: Record<string, string> = {
  Mobile: 'tabler:device-mobile',
  Desktop: 'tabler:device-desktop',
  Tablet: 'tabler:device-tablet',
  Bot: 'tabler:robot',
  Other: 'tabler:world'
}

export default function LiveClickFeed({
  clicks,
  selectedCountry,
  highlightedEventKey = null,
  onClear,
  maxHeight = 420
}: LiveClickFeedProps) {
  const itemRefs = useRef<Record<string, HTMLDivElement | null>>({})

  useEffect(() => {
    if (!highlightedEventKey) return
    const target = itemRefs.current[highlightedEventKey]
    if (target) {
      target.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    }
  }, [highlightedEventKey])

  const visibleClicks = selectedCountry
    ? clicks.filter(c => (c.country || '').toUpperCase() === selectedCountry)
    : clicks

  return (
    <Box className='flex h-full flex-col'>
      <Box className='mb-3 flex items-center justify-between gap-2'>
        <Box>
          <Typography variant='subtitle1' fontWeight={700}>
            Live Click Feed
          </Typography>
          <Typography variant='caption' color='text.secondary'>
            {selectedCountry
              ? `Showing ${visibleClicks.length} event(s) in ${COUNTRY_BY_ISO2[selectedCountry]?.name ?? selectedCountry}`
              : `Latest ${visibleClicks.length} incoming redirect events`}
          </Typography>
        </Box>
        {onClear && clicks.length > 0 && (
          <Tooltip title='Clear feed'>
            <IconButton size='small' onClick={onClear} aria-label='Clear live feed'>
              <Icon icon='tabler:eraser' width={17} />
            </IconButton>
          </Tooltip>
        )}
      </Box>

      {visibleClicks.length === 0 ? (
        <Box className='flex flex-1 flex-col items-center justify-center rounded-xl border border-dashed border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-6 text-center'>
          <Icon icon='tabler:activity' width={28} className='mb-2 text-[var(--text-muted)]' />
          <Typography variant='body2' fontWeight={600} color='text.secondary'>
            Waiting for live clicks...
          </Typography>
          <Typography variant='caption' color='text.secondary' className='mt-0.5'>
            Open any short link to see telemetry appear here in real time.
          </Typography>
        </Box>
      ) : (
        <Box
          data-testid='live-click-feed-list'
          className='flex flex-col gap-2 overflow-y-auto pr-1'
          sx={{ maxHeight }}
        >
          {visibleClicks.map((ev, idx) => {
            const eventKey = buildLiveEventKey(ev)
            const isHighlighted = highlightedEventKey === eventKey
            const countryCode = ev.country ? ev.country.toUpperCase() : null
            const countryName = countryCode
              ? (COUNTRY_BY_ISO2[countryCode]?.name ?? countryCode)
              : 'Local / Unknown'
            const geoLabel = countryCode
              ? ev.city
                ? `${ev.city}, ${countryCode}`
                : `${countryCode} · ${countryName}`
              : 'Local'
            const devIcon = DEVICE_ICON[ev.device_type] ?? 'tabler:world'
            const displaySlug = ev.domain ? `${ev.domain}/${ev.short_code}` : `/${ev.short_code}`

            return (
              <Box
                key={`${eventKey}-${idx}`}
                ref={(el: HTMLDivElement | null) => {
                  itemRefs.current[eventKey] = el
                }}
                data-highlighted={isHighlighted ? 'true' : 'false'}
                className={`flex items-start justify-between gap-2 rounded-xl border px-3 py-2.5 transition-all ${
                  isHighlighted
                    ? 'border-indigo-500 bg-indigo-500/10 ring-1 ring-indigo-500/40'
                    : 'border-[var(--border-hairline)] bg-[var(--bg-canvas)]'
                }`}
              >
                <Box className='min-w-0 flex-1'>
                  <Box className='flex flex-wrap items-center gap-1.5'>
                    <Link
                      href={`/dashboard/links/${ev.short_url_id}`}
                      className='font-mono text-xs font-bold text-[var(--accent-text)] no-underline hover:underline'
                    >
                      {displaySlug}
                    </Link>
                    <Chip
                      size='small'
                      label={geoLabel}
                      variant='outlined'
                      sx={{ height: 20, fontSize: '0.68rem', fontWeight: 600 }}
                    />
                    {ev.source === 'qr' && (
                      <Chip
                        size='small'
                        icon={<Icon icon='tabler:qrcode' width={12} />}
                        label='QR'
                        color='primary'
                        sx={{ height: 20, fontSize: '0.68rem', fontWeight: 700 }}
                      />
                    )}
                    {ev.route_label && (
                      <Chip
                        size='small'
                        icon={<Icon icon='tabler:route' width={12} />}
                        label={ev.route_label}
                        color='secondary'
                        variant='outlined'
                        sx={{ height: 20, fontSize: '0.68rem', fontWeight: 600 }}
                      />
                    )}
                  </Box>
                  <Box className='mt-1 flex flex-wrap items-center gap-2 text-xs text-[var(--text-muted)]'>
                    <span className='inline-flex items-center gap-1'>
                      <Icon icon={devIcon} width={13} />
                      {ev.browser} · {ev.os}
                    </span>
                    <span>•</span>
                    <span className='truncate'>{ev.referrer_domain || 'Direct'}</span>
                  </Box>
                </Box>

                <Typography
                  variant='caption'
                  color='text.secondary'
                  className='shrink-0 tabular-nums'
                  sx={{ fontSize: '0.7rem' }}
                >
                  {formatRelativeTime(ev.clicked_at)}
                </Typography>
              </Box>
            )
          })}
        </Box>
      )}
    </Box>
  )
}
