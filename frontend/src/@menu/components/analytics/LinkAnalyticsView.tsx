'use client'

import { useState } from 'react'

import Link from 'next/link'

import { Icon } from '@iconify/react/offline'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import Chip from '@mui/material/Chip'
import Grid from '@mui/material/Grid'
import Skeleton from '@mui/material/Skeleton'
import Typography from '@mui/material/Typography'

import { extractApiErrorMessage } from '@/api/api'
import { buildLinkAnalyticsExportUrl } from '@/api-actions/analyticsActions'
import { formatDateRangeLabel } from '@/utils/dateTimePicker'
import { computeLinkStatus, formatDateTime, formatNumber } from '@/utils/formatters'
import { isSafeHttpUrl, truncateDisplayUrl } from '@/utils/urlUtils'
import { useToast } from '@core/hooks/useToast'
import BreakdownCard from '@menu/components/analytics/components/BreakdownCard'
import ClicksLineChart from '@menu/components/analytics/components/ClicksLineChart'
import DateRangeFilterBar from '@menu/components/analytics/components/DateRangeFilterBar'
import LiveClickFeed from '@menu/components/analytics/components/LiveClickFeed'
import WorldClickMap from '@menu/components/analytics/components/WorldClickMap'
import { useLinkAnalytics } from '@menu/components/analytics/hooks/useAnalytics'
import { useLiveClickStream } from '@menu/components/analytics/hooks/useLiveClickStream'
import type { AnalyticsDateFilter } from '@menu/components/analytics/types/analyticsTypes'
import QrCodeModal from '@menu/components/shortener/QrCodeModal'

interface LinkAnalyticsViewProps {
  linkId: number
}

const STATUS_BADGE = {
  active: { label: 'Active', color: 'success' as const },
  paused: { label: 'Paused', color: 'warning' as const },
  scheduled: { label: 'Scheduled', color: 'info' as const },
  expired: { label: 'Expired', color: 'error' as const },
  limit_reached: { label: 'Limit Reached', color: 'error' as const }
}

export default function LinkAnalyticsView({ linkId }: LinkAnalyticsViewProps) {
  const { showToast } = useToast()
  const [dateFilter, setDateFilter] = useState<AnalyticsDateFilter>({ days: 30 })
  const [qrOpen, setQrOpen] = useState(false)
  const [showLiveSection, setShowLiveSection] = useState(false)
  const [selectedCountry, setSelectedCountry] = useState<string | null>(null)
  const [highlightedEventKey, setHighlightedEventKey] = useState<string | null>(null)

  const { data, isLoading, error } = useLinkAnalytics(linkId, dateFilter)
  const liveStream = useLiveClickStream({ linkId, enabled: showLiveSection })

  if (isLoading) {
    return (
      <Box className='flex flex-col gap-4'>
        <Skeleton variant='rounded' height={110} />
        <Skeleton variant='rounded' height={280} />
      </Box>
    )
  }

  if (error || !data) {
    return (
      <Box className='flex flex-col gap-4'>
        <Button
          component={Link}
          href='/dashboard'
          startIcon={<Icon icon='tabler:arrow-left' width={18} />}
          sx={{ alignSelf: 'flex-start' }}
        >
          Back to Dashboard
        </Button>
        <Alert severity='error'>
          {extractApiErrorMessage(error, 'Unable to load analytics for this link.')}
        </Alert>
      </Box>
    )
  }

  const { link } = data
  const badge = STATUS_BADGE[computeLinkStatus(link)]
  const periodLabel =
    dateFilter.startDate && dateFilter.endDate
      ? formatDateRangeLabel(dateFilter.startDate, dateFilter.endDate)
      : `${data.days}d`
  const exportHref = buildLinkAnalyticsExportUrl(link.id, dateFilter)
  const exportFilename =
    dateFilter.startDate && dateFilter.endDate
      ? `analytics-${link.short_code}-${dateFilter.startDate}_to_${dateFilter.endDate}.csv`
      : `analytics-${link.short_code}-${data.days}d.csv`

  const copyShortUrl = async () => {
    try {
      await navigator.clipboard.writeText(link.short_url)
      showToast('Short URL copied.', 'success')
    } catch {
      showToast('Unable to copy automatically.', 'warning')
    }
  }

  return (
    <Box className='flex flex-col gap-6'>
      <Box className='flex flex-wrap items-center justify-between gap-3'>
        <Button
          component={Link}
          href='/dashboard'
          color='inherit'
          startIcon={<Icon icon='tabler:arrow-left' width={18} />}
        >
          Back to Dashboard
        </Button>

        <DateRangeFilterBar value={dateFilter} onChange={setDateFilter} />
      </Box>

      <Card>
        <CardContent className='flex flex-col justify-between gap-4 p-5 sm:flex-row sm:items-center'>
          <Box className='min-w-0'>
            <Box className='mb-1 flex flex-wrap items-center gap-2'>
              <Typography variant='h6' fontWeight={700}>
                {link.title || `/${link.short_code}`}
              </Typography>
              <Chip label={badge.label} color={badge.color} size='small' />
            </Box>
            {isSafeHttpUrl(link.short_url) && (
              <Typography variant='body2' className='font-mono'>
                <a
                  href={link.short_url}
                  target='_blank'
                  rel='noopener noreferrer'
                  className='text-[var(--accent-text)] no-underline hover:underline'
                >
                  {link.short_url}
                </a>
              </Typography>
            )}
            <Typography variant='caption' color='text.secondary' display='block' className='mt-1 break-all'>
              Destination: {truncateDisplayUrl(link.original_url, 80)} • Created{' '}
              {formatDateTime(link.created_at)}
            </Typography>
          </Box>

          <Box className='flex flex-wrap items-center gap-2'>
            <Button
              variant={showLiveSection ? 'contained' : 'outlined'}
              color={showLiveSection ? 'secondary' : 'inherit'}
              size='small'
              onClick={() => setShowLiveSection(prev => !prev)}
              startIcon={<Icon icon='tabler:radar' width={16} />}
            >
              {showLiveSection ? 'Hide Live Map' : 'Live Map'}
            </Button>
            <Button
              component='a'
              href={exportHref}
              download={exportFilename}
              variant='outlined'
              size='small'
              startIcon={<Icon icon='tabler:file-spreadsheet' width={16} />}
            >
              Export CSV
            </Button>
            <Button
              variant='outlined'
              size='small'
              onClick={() => void copyShortUrl()}
              startIcon={<Icon icon='tabler:copy' width={16} />}
            >
              Copy
            </Button>
            <Button
              variant='contained'
              size='small'
              onClick={() => setQrOpen(true)}
              startIcon={<Icon icon='tabler:qrcode' width={16} />}
            >
              QR Studio
            </Button>
          </Box>
        </CardContent>
      </Card>

      <Grid container spacing={2.5}>
        <Grid item xs={12} sm={6} md={3}>
          <Card>
            <CardContent className='p-5'>
              <Typography variant='caption' color='text.secondary' fontWeight={600}>
                Lifetime Clicks
              </Typography>
              <Typography variant='h5' fontWeight={800} className='mt-1'>
                {formatNumber(link.click_count)}
              </Typography>
            </CardContent>
          </Card>
        </Grid>
        <Grid item xs={12} sm={6} md={3}>
          <Card>
            <CardContent className='p-5'>
              <Typography variant='caption' color='text.secondary' fontWeight={600}>
                Clicks ({periodLabel})
              </Typography>
              <Typography variant='h5' fontWeight={800} className='mt-1'>
                {formatNumber(data.period_clicks)}
              </Typography>
            </CardContent>
          </Card>
        </Grid>
        <Grid item xs={12} sm={6} md={3}>
          <Card>
            <CardContent className='p-5'>
              <Typography variant='caption' color='text.secondary' fontWeight={600}>
                Unique Visitors ({periodLabel})
              </Typography>
              <Typography variant='h5' fontWeight={800} className='mt-1'>
                {formatNumber(data.unique_visitors)}
              </Typography>
            </CardContent>
          </Card>
        </Grid>
        <Grid item xs={12} sm={6} md={3}>
          <Card>
            <CardContent className='p-5'>
              <Typography variant='caption' color='text.secondary' fontWeight={600}>
                Click Cap
              </Typography>
              <Typography variant='h5' fontWeight={800} className='mt-1'>
                {link.max_clicks !== null ? formatNumber(link.max_clicks) : 'Unlimited'}
              </Typography>
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      {showLiveSection && (
        <Grid container spacing={3}>
          <Grid item xs={12} lg={8}>
            <Card>
              <CardContent className='p-5'>
                <Box className='mb-3 flex flex-wrap items-center justify-between gap-2'>
                  <Box className='flex items-center gap-2'>
                    <Typography variant='subtitle1' fontWeight={700}>
                      Live Click Map (/{link.short_code})
                    </Typography>
                    <Chip
                      size='small'
                      color={liveStream.status === 'live' ? 'success' : 'default'}
                      label={liveStream.status}
                    />
                  </Box>
                  <Button
                    size='small'
                    variant='outlined'
                    onClick={liveStream.togglePause}
                    startIcon={
                      <Icon icon={liveStream.paused ? 'tabler:play' : 'tabler:pause'} width={15} />
                    }
                  >
                    {liveStream.paused ? 'Resume' : 'Pause'}
                  </Button>
                </Box>
                <WorldClickMap
                  countryCounts={liveStream.countryCounts}
                  unresolvedCount={liveStream.unresolvedCount}
                  lastUnresolvedAtMs={liveStream.lastUnresolvedAtMs}
                  beacons={liveStream.beacons}
                  selectedCountry={selectedCountry}
                  onSelectCountry={setSelectedCountry}
                  onSelectBeacon={setHighlightedEventKey}
                  compact
                />
              </CardContent>
            </Card>
          </Grid>
          <Grid item xs={12} lg={4}>
            <Card className='h-full'>
              <CardContent className='h-full p-5'>
                <LiveClickFeed
                  clicks={liveStream.clicks}
                  selectedCountry={selectedCountry}
                  highlightedEventKey={highlightedEventKey}
                  onClear={liveStream.clearFeed}
                  maxHeight={280}
                />
              </CardContent>
            </Card>
          </Grid>
        </Grid>
      )}

      <Card>
        <CardContent className='p-5'>
          <Typography variant='subtitle1' fontWeight={700} className='mb-3'>
            Daily Click Activity
          </Typography>
          <ClicksLineChart series={data.daily_series} />
        </CardContent>
      </Card>

      {data.route_breakdown && data.route_breakdown.length > 0 && (
        <Card>
          <CardContent className='p-5'>
            <Typography variant='subtitle1' fontWeight={700} className='mb-3'>
              Routing & A/B Variant Performance
            </Typography>
            <Box className='grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3'>
              {data.route_breakdown.map(item => {
                const sharePct =
                  data.period_clicks > 0
                    ? Math.round((item.clicks / data.period_clicks) * 100)
                    : 0
                return (
                  <Box
                    key={item.label}
                    className='rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3.5'
                  >
                    <Box className='flex items-center justify-between gap-2'>
                      <Typography variant='subtitle2' fontWeight={700} noWrap>
                        {item.label}
                      </Typography>
                      <Chip size='small' label={`${sharePct}%`} color='secondary' />
                    </Box>
                    <Box className='mt-2 flex items-baseline justify-between'>
                      <Typography variant='h6' fontWeight={800}>
                        {formatNumber(item.clicks)} clicks
                      </Typography>
                      <Typography variant='caption' color='text.secondary'>
                        {formatNumber(item.unique_visitors)} unique
                      </Typography>
                    </Box>
                  </Box>
                )
              })}
            </Box>
          </CardContent>
        </Card>
      )}

      <Grid container spacing={3}>
        <Grid item xs={12} md={6}>
          <BreakdownCard title='Top Referrers' items={data.top_referrers} />
        </Grid>
        <Grid item xs={12} md={6}>
          <BreakdownCard title='Traffic Source (Direct vs QR)' items={data.sources || []} />
        </Grid>
        <Grid item xs={12} md={6}>
          <BreakdownCard title='Devices' items={data.devices} />
        </Grid>
        <Grid item xs={12} md={6}>
          <BreakdownCard title='Browsers' items={data.browsers} />
        </Grid>
        <Grid item xs={12} md={6}>
          <BreakdownCard title='Operating Systems' items={data.operating_systems} />
        </Grid>
        <Grid item xs={12} md={6}>
          <BreakdownCard title='Countries' items={data.countries} />
        </Grid>
      </Grid>

      <QrCodeModal
        open={qrOpen}
        onClose={() => setQrOpen(false)}
        shortCode={link.short_code}
        shortUrl={link.short_url}
        linkId={link.id}
      />
    </Box>
  )
}
