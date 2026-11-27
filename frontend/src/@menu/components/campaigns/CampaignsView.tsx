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
import { formatDateRangeLabel } from '@/utils/dateTimePicker'
import { formatNumber } from '@/utils/formatters'
import BreakdownCard from '@menu/components/analytics/components/BreakdownCard'
import ClicksLineChart from '@menu/components/analytics/components/ClicksLineChart'
import DateRangeFilterBar from '@menu/components/analytics/components/DateRangeFilterBar'
import { useCampaignDetail, useCampaignsList } from '@menu/components/analytics/hooks/useAnalytics'
import type { AnalyticsDateFilter } from '@menu/components/analytics/types/analyticsTypes'

export default function CampaignsView() {
  const [dateFilter, setDateFilter] = useState<AnalyticsDateFilter>({ days: 30 })
  const [selectedTag, setSelectedTag] = useState<string | null>(null)

  const { data: campaigns, isLoading, error } = useCampaignsList(dateFilter)
  const {
    data: detail,
    isLoading: detailLoading,
    error: detailError
  } = useCampaignDetail(selectedTag, dateFilter)

  const periodLabel =
    dateFilter.startDate && dateFilter.endDate
      ? formatDateRangeLabel(dateFilter.startDate, dateFilter.endDate)
      : `${dateFilter.days}d`

  if (selectedTag) {
    return (
      <Box className='flex flex-col gap-6'>
        <Box className='flex flex-wrap items-center justify-between gap-3'>
          <Button
            color='inherit'
            onClick={() => setSelectedTag(null)}
            startIcon={<Icon icon='tabler:arrow-left' width={18} />}
          >
            All Campaigns
          </Button>
          <DateRangeFilterBar value={dateFilter} onChange={setDateFilter} />
        </Box>

        {detailLoading ? (
          <Box className='flex flex-col gap-4'>
            <Skeleton variant='rounded' height={110} />
            <Skeleton variant='rounded' height={280} />
          </Box>
        ) : detailError || !detail ? (
          <Alert severity='error'>
            {extractApiErrorMessage(detailError, 'Unable to load campaign analytics.')}
          </Alert>
        ) : (
          <>
            <Card>
              <CardContent className='p-5'>
                <Box className='flex flex-wrap items-center justify-between gap-3'>
                  <Box className='flex items-center gap-2.5'>
                    <Chip
                      label={`#${detail.name}`}
                      sx={{
                        bgcolor: detail.color,
                        color: '#fff',
                        fontWeight: 700,
                        fontSize: '0.85rem'
                      }}
                    />
                    <Typography variant='h5' fontWeight={800} className='editorial-serif'>
                      Campaign Analytics
                    </Typography>
                  </Box>
                  <Typography variant='body2' color='text.secondary'>
                    {detail.link_count} link(s) in campaign
                  </Typography>
                </Box>
              </CardContent>
            </Card>

            <Grid container spacing={3}>
              <Grid item xs={12} sm={6} md={3}>
                <Card>
                  <CardContent className='p-5'>
                    <Typography variant='caption' color='text.secondary' fontWeight={600}>
                      Links in Campaign
                    </Typography>
                    <Typography variant='h5' fontWeight={800} className='mt-1'>
                      {formatNumber(detail.link_count)}
                    </Typography>
                  </CardContent>
                </Card>
              </Grid>
              <Grid item xs={12} sm={6} md={3}>
                <Card>
                  <CardContent className='p-5'>
                    <Typography variant='caption' color='text.secondary' fontWeight={600}>
                      All-Time Clicks
                    </Typography>
                    <Typography variant='h5' fontWeight={800} className='mt-1'>
                      {formatNumber(detail.total_clicks)}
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
                      {formatNumber(detail.period_clicks)}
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
                      {formatNumber(detail.unique_visitors)}
                    </Typography>
                  </CardContent>
                </Card>
              </Grid>
            </Grid>

            <Card>
              <CardContent className='p-5'>
                <Typography variant='subtitle1' fontWeight={700} className='mb-3'>
                  Combined Daily Click Activity
                </Typography>
                <ClicksLineChart series={detail.daily_series} />
              </CardContent>
            </Card>

            {detail.top_links.length > 0 && (
              <Card>
                <CardContent className='p-5'>
                  <Typography variant='subtitle1' fontWeight={700} className='mb-3'>
                    Top Performing Links in #{detail.name}
                  </Typography>
                  <Box className='flex flex-col gap-2'>
                    {detail.top_links.map(lnk => (
                      <Box
                        key={lnk.id}
                        className='flex flex-col gap-1 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3.5 py-2.5 sm:flex-row sm:items-center sm:justify-between sm:gap-3'
                      >
                        <Box className='min-w-0 flex-1'>
                          <Link
                            href={`/dashboard/links/${lnk.id}`}
                            className='font-mono text-sm font-bold text-[var(--accent-text)] no-underline hover:underline'
                          >
                            /{lnk.short_code}
                          </Link>
                          {lnk.title && (
                            <Typography variant='caption' color='text.secondary' className='ml-2'>
                              {lnk.title}
                            </Typography>
                          )}
                        </Box>
                        <Typography variant='body2' fontWeight={700} className='tabular-nums'>
                          {formatNumber(lnk.period_clicks)} clicks ({formatNumber(lnk.total_clicks)} total)
                        </Typography>
                      </Box>
                    ))}
                  </Box>
                </CardContent>
              </Card>
            )}

            <Grid container spacing={3}>
              <Grid item xs={12} md={6}>
                <BreakdownCard title='Top Referrers' items={detail.top_referrers} />
              </Grid>
              <Grid item xs={12} md={6}>
                <BreakdownCard title='Traffic Source (Direct vs QR)' items={detail.sources || []} />
              </Grid>
              <Grid item xs={12} md={6}>
                <BreakdownCard title='Devices' items={detail.devices} />
              </Grid>
              <Grid item xs={12} md={6}>
                <BreakdownCard title='Browsers' items={detail.browsers} />
              </Grid>
              <Grid item xs={12} md={6}>
                <BreakdownCard title='Operating Systems' items={detail.operating_systems} />
              </Grid>
              <Grid item xs={12} md={6}>
                <BreakdownCard title='Countries' items={detail.countries} />
              </Grid>
            </Grid>
          </>
        )}
      </Box>
    )
  }

  return (
    <Box className='flex flex-col gap-6'>
      <Box className='flex flex-col justify-between gap-3 sm:flex-row sm:items-center'>
        <Box>
          <Typography
            variant='h4'
            fontWeight={800}
            className='editorial-serif'
            color='text.primary'
          >
            Campaigns
          </Typography>
          <Typography variant='body2' color='text.secondary'>
            Organize links with tags to view combined multi-link campaign performance.
          </Typography>
        </Box>
        <DateRangeFilterBar value={dateFilter} onChange={setDateFilter} />
      </Box>

      {error && (
        <Alert severity='error'>
          {extractApiErrorMessage(error, 'Failed to load campaign tags.')}
        </Alert>
      )}

      {isLoading ? (
        <Grid container spacing={3}>
          {Array.from({ length: 4 }).map((_, i) => (
            <Grid item xs={12} sm={6} md={4} key={i}>
              <Skeleton variant='rounded' height={140} />
            </Grid>
          ))}
        </Grid>
      ) : !campaigns || campaigns.length === 0 ? (
        <Card>
          <CardContent className='flex flex-col items-center justify-center p-10 text-center'>
            <Icon icon='tabler:tags' width={36} className='mb-2 text-[var(--text-muted)]' />
            <Typography variant='h6' fontWeight={700}>
              No campaign tags yet
            </Typography>
            <Typography variant='body2' color='text.secondary' className='mt-1 max-w-md'>
              Add tags when creating or editing links (or via Bulk CSV Import) to group them into
              campaigns and track combined analytics here.
            </Typography>
            <Button
              component={Link}
              href='/dashboard'
              variant='contained'
              className='mt-4'
              startIcon={<Icon icon='tabler:arrow-left' width={16} />}
            >
              Go to Links
            </Button>
          </CardContent>
        </Card>
      ) : (
        <Grid container spacing={3}>
          {campaigns.map(c => (
            <Grid item xs={12} sm={6} md={4} key={c.id}>
              <Card
                onClick={() => setSelectedTag(c.name)}
                sx={{
                  cursor: 'pointer',
                  transition: 'transform 0.15s ease, border-color 0.15s ease',
                  '&:hover': { transform: 'translateY(-2px)', borderColor: 'primary.main' }
                }}
              >
                <CardContent className='flex flex-col gap-3 p-5'>
                  <Box className='flex items-center justify-between gap-2'>
                    <Chip
                      label={`#${c.name}`}
                      size='small'
                      sx={{
                        bgcolor: c.color,
                        color: '#fff',
                        fontWeight: 700
                      }}
                    />
                    <Typography variant='caption' color='text.secondary'>
                      {c.link_count} link(s)
                    </Typography>
                  </Box>
                  <Box className='flex items-baseline justify-between'>
                    <Typography variant='h5' fontWeight={800} className='tabular-nums'>
                      {formatNumber(c.period_clicks)}
                      <Typography component='span' variant='caption' color='text.secondary' className='ml-1'>
                        clicks ({periodLabel})
                      </Typography>
                    </Typography>
                    <Typography variant='caption' color='text.secondary'>
                      {formatNumber(c.unique_visitors)} unique
                    </Typography>
                  </Box>
                  <Typography variant='caption' color='primary.main' fontWeight={600}>
                    View campaign analytics &rarr;
                  </Typography>
                </CardContent>
              </Card>
            </Grid>
          ))}
        </Grid>
      )}
    </Box>
  )
}
