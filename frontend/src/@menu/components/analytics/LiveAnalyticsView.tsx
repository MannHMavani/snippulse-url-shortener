'use client'

import { useMemo, useState } from 'react'

import Link from 'next/link'

import { Icon } from '@iconify/react/offline'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import Chip from '@mui/material/Chip'
import Grid from '@mui/material/Grid'
import MenuItem from '@mui/material/MenuItem'
import Select from '@mui/material/Select'
import Typography from '@mui/material/Typography'

import { formatNumber } from '@/utils/formatters'
import LiveClickFeed from '@menu/components/analytics/components/LiveClickFeed'
import WorldClickMap from '@menu/components/analytics/components/WorldClickMap'
import { COUNTRY_BY_ISO2 } from '@menu/components/analytics/data/worldMapData'
import { useLiveClickStream } from '@menu/components/analytics/hooks/useLiveClickStream'
import { useCustomDomainsList } from '@menu/components/domains/hooks/useCustomDomains'
import { useLinksList } from '@menu/components/links/hooks/useLinks'

const STATUS_STYLE = {
  live: { label: 'Live', color: 'success' as const },
  connecting: { label: 'Connecting', color: 'info' as const },
  reconnecting: { label: 'Reconnecting', color: 'warning' as const },
  paused: { label: 'Paused', color: 'default' as const },
  error: { label: 'Disconnected', color: 'error' as const }
}

export default function LiveAnalyticsView() {
  const [selectedLinkId, setSelectedLinkId] = useState<number | 'all'>('all')
  const [selectedDomainId, setSelectedDomainId] = useState<number | 'all'>('all')
  const [selectedCountry, setSelectedCountry] = useState<string | null>(null)
  const [highlightedEventKey, setHighlightedEventKey] = useState<string | null>(null)

  const { data: linksData } = useLinksList({ limit: 50, offset: 0, search: '', status: 'all' })
  const { data: customDomains } = useCustomDomainsList(false)

  const scopedLinkId = selectedLinkId === 'all' ? null : selectedLinkId
  const scopedDomainId = selectedDomainId === 'all' ? null : selectedDomainId

  const filteredLinks = useMemo(() => {
    const items = linksData?.items ?? []
    if (scopedDomainId === null) return items
    if (scopedDomainId === 0) return items.filter(item => !item.domain_id)
    return items.filter(item => item.domain_id === scopedDomainId)
  }, [linksData?.items, scopedDomainId])

  const {
    status,
    paused,
    togglePause,
    clearFeed,
    clicks,
    countryCounts,
    unresolvedCount,
    lastUnresolvedAtMs,
    beacons,
    sessionClicks
  } = useLiveClickStream({ linkId: scopedLinkId, domainId: scopedDomainId, enabled: true })

  const statusMeta = STATUS_STYLE[status]
  const activeCountryCount = Object.values(countryCounts).filter(c => c > 0).length
  const total24hAndLive =
    Object.values(countryCounts).reduce((acc, val) => acc + val, 0) + unresolvedCount

  const topCountry = useMemo(() => {
    const entries = Object.entries(countryCounts).filter(([, v]) => v > 0)
    if (entries.length === 0) return '—'
    entries.sort((a, b) => b[1] - a[1])
    const [iso2] = entries[0]
    return COUNTRY_BY_ISO2[iso2]?.name ?? iso2
  }, [countryCounts])

  return (
    <Box className='flex flex-col gap-6'>
      <Box className='flex flex-col justify-between gap-3 sm:flex-row sm:items-center'>
        <Box>
          <Box className='flex flex-wrap items-center gap-2.5'>
            <Typography
              variant='h4'
              fontWeight={800}
              className='editorial-serif'
              color='text.primary'
            >
              Live Click Stream
            </Typography>
            <Chip
              size='small'
              color={statusMeta.color}
              label={statusMeta.label}
              icon={
                <Box
                  component='span'
                  className={status === 'live' ? 'snippulse-live-dot' : undefined}
                  sx={{
                    width: 8,
                    height: 8,
                    borderRadius: '50%',
                    bgcolor: 'currentColor',
                    ml: '6px !important'
                  }}
                />
              }
              sx={{ fontWeight: 700 }}
            />
          </Box>
          <Typography variant='body2' color='text.secondary'>
            Real-time anonymized redirect telemetry streamed over Redis Pub/Sub.
          </Typography>
        </Box>

        <Box className='flex w-full flex-col gap-2 sm:w-auto sm:flex-row sm:flex-wrap sm:items-center'>
          {customDomains && customDomains.length > 0 && (
            <Select
              size='small'
              aria-label='Filter live stream by domain'
              value={selectedDomainId}
              onChange={e => {
                const val = e.target.value
                setSelectedDomainId(val === 'all' ? 'all' : Number(val))
                setSelectedLinkId('all')
                setSelectedCountry(null)
                setHighlightedEventKey(null)
              }}
              sx={{ width: { xs: '100%', sm: 180 } }}
            >
              <MenuItem value='all'>All Domains</MenuItem>
              <MenuItem value={0}>Default Domain</MenuItem>
              {customDomains.map(dom => (
                <MenuItem key={dom.id} value={dom.id}>
                  {dom.domain}
                </MenuItem>
              ))}
            </Select>
          )}

          <Select
            size='small'
            aria-label='Filter live stream by short link'
            value={selectedLinkId}
            onChange={e => {
              const val = e.target.value
              setSelectedLinkId(val === 'all' ? 'all' : Number(val))
              setSelectedCountry(null)
              setHighlightedEventKey(null)
            }}
            sx={{ width: { xs: '100%', sm: 210 } }}
          >
            <MenuItem value='all'>All Short Links</MenuItem>
            {filteredLinks.map(item => (
              <MenuItem key={item.id} value={item.id}>
                /{item.short_code} {item.title ? `— ${item.title}` : ''}
              </MenuItem>
            ))}
          </Select>

          <Box className='flex flex-wrap items-center gap-2'>
            <Button
              variant='outlined'
              size='small'
              onClick={togglePause}
              startIcon={<Icon icon={paused ? 'tabler:play' : 'tabler:pause'} width={16} />}
              sx={{ height: 38 }}
            >
              {paused ? 'Resume' : 'Pause'}
            </Button>

            <Button
              component={Link}
              href='/dashboard'
              variant='outlined'
              size='small'
              startIcon={<Icon icon='tabler:arrow-left' width={16} />}
              sx={{ height: 38 }}
            >
              Dashboard
            </Button>
          </Box>
        </Box>
      </Box>

      {/* Live KPI Strip */}
      <Grid container spacing={2.5}>
        {[
          {
            label: '24h + Live Clicks',
            value: formatNumber(total24hAndLive),
            icon: 'tabler:click',
            color: 'bg-[var(--badge-indigo-bg)] text-[var(--badge-indigo-fg)]'
          },
          {
            label: 'Live Session Events',
            value: formatNumber(sessionClicks),
            icon: 'tabler:activity',
            color: 'bg-[var(--badge-emerald-bg)] text-[var(--badge-emerald-fg)]'
          },
          {
            label: 'Active Countries',
            value: formatNumber(activeCountryCount),
            icon: 'tabler:world',
            color: 'bg-[var(--badge-sky-bg)] text-[var(--badge-sky-fg)]'
          },
          {
            label: 'Top Country',
            value: topCountry,
            icon: 'tabler:map-pin',
            color: 'bg-[var(--badge-amber-bg)] text-[var(--badge-amber-fg)]'
          }
        ].map(card => (
          <Grid item xs={12} sm={6} lg={3} key={card.label}>
            <Card>
              <CardContent className='flex items-center justify-between p-5'>
                <Box className='min-w-0'>
                  <Typography variant='caption' color='text.secondary' fontWeight={600}>
                    {card.label}
                  </Typography>
                  <Typography variant='h5' fontWeight={800} noWrap className='mt-0.5 tabular-nums'>
                    {card.value}
                  </Typography>
                </Box>
                <Box
                  className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${card.color}`}
                >
                  <Icon icon={card.icon} width={22} />
                </Box>
              </CardContent>
            </Card>
          </Grid>
        ))}
      </Grid>

      {/* Map + Feed */}
      <Grid container spacing={3}>
        <Grid item xs={12} lg={8}>
          <Card className='h-full'>
            <CardContent className='p-5'>
              <Box className='mb-3 flex flex-wrap items-center justify-between gap-2'>
                <Box>
                  <Typography variant='subtitle1' fontWeight={700}>
                    Global Click Heatmap
                  </Typography>
                  <Typography variant='caption' color='text.secondary'>
                    Shading reflects 24h traffic density; pulsing beacons highlight real-time clicks
                  </Typography>
                </Box>
              </Box>
              <WorldClickMap
                countryCounts={countryCounts}
                unresolvedCount={unresolvedCount}
                lastUnresolvedAtMs={lastUnresolvedAtMs}
                beacons={beacons}
                selectedCountry={selectedCountry}
                onSelectCountry={setSelectedCountry}
                onSelectBeacon={setHighlightedEventKey}
              />
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} lg={4}>
          <Card className='h-full'>
            <CardContent className='h-full p-5'>
              <LiveClickFeed
                clicks={clicks}
                selectedCountry={selectedCountry}
                highlightedEventKey={highlightedEventKey}
                onClear={clearFeed}
                maxHeight={430}
              />
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </Box>
  )
}
