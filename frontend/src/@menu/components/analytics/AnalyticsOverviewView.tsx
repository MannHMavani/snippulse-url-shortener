'use client'

import { useState } from 'react'

import { Icon } from '@iconify/react/offline'
import Box from '@mui/material/Box'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import Grid from '@mui/material/Grid'
import Skeleton from '@mui/material/Skeleton'
import Typography from '@mui/material/Typography'

import { formatDateRangeLabel } from '@/utils/dateTimePicker'
import { formatNumber } from '@/utils/formatters'
import ClicksLineChart from '@menu/components/analytics/components/ClicksLineChart'
import DateRangeFilterBar from '@menu/components/analytics/components/DateRangeFilterBar'
import { useAnalyticsOverview } from '@menu/components/analytics/hooks/useAnalytics'
import type { AnalyticsDateFilter } from '@menu/components/analytics/types/analyticsTypes'

const KPI_CARDS = [
  {
    key: 'total_links',
    label: 'Total Links',
    icon: 'tabler:link',
    color: 'bg-[var(--badge-indigo-bg)] text-[var(--badge-indigo-fg)]'
  },
  {
    key: 'active_links',
    label: 'Active Links',
    icon: 'tabler:activity',
    color: 'bg-[var(--badge-emerald-bg)] text-[var(--badge-emerald-fg)]'
  },
  {
    key: 'period_clicks',
    label: 'Period Clicks',
    icon: 'tabler:click',
    color: 'bg-[var(--badge-sky-bg)] text-[var(--badge-sky-fg)]'
  },
  {
    key: 'unique_visitors',
    label: 'Unique Visitors',
    icon: 'tabler:users',
    color: 'bg-[var(--badge-amber-bg)] text-[var(--badge-amber-fg)]'
  }
] as const

export default function AnalyticsOverviewView() {
  const [dateFilter, setDateFilter] = useState<AnalyticsDateFilter>({ days: 30 })
  const { data, isLoading } = useAnalyticsOverview(dateFilter)

  const rangeSubtitle =
    data?.start_date && data?.end_date
      ? formatDateRangeLabel(data.start_date, data.end_date)
      : `Last ${dateFilter.days} days`

  return (
    <Box className='flex flex-col gap-5'>
      <Grid container spacing={2.5}>
        {KPI_CARDS.map(item => {
          const val = data ? data[item.key] : 0
          return (
            <Grid item xs={12} sm={6} lg={3} key={item.key}>
              <Card>
                <CardContent className='flex items-center justify-between p-5'>
                  <Box>
                    <Typography variant='caption' color='text.secondary' fontWeight={600}>
                      {item.label}
                    </Typography>
                    {isLoading ? (
                      <Skeleton width={70} height={36} />
                    ) : (
                      <Typography variant='h5' fontWeight={800} className='mt-0.5 tabular-nums'>
                        {formatNumber(val)}
                      </Typography>
                    )}
                    {item.key === 'period_clicks' && data && (
                      <Typography variant='caption' color='text.secondary' className='tabular-nums'>
                        Lifetime: {formatNumber(data.total_clicks)}
                      </Typography>
                    )}
                  </Box>
                  <Box className={`flex h-11 w-11 items-center justify-center rounded-xl ${item.color}`}>
                    <Icon icon={item.icon} width={22} />
                  </Box>
                </CardContent>
              </Card>
            </Grid>
          )
        })}
      </Grid>

      <Card>
        <CardContent className='p-5'>
          <Box className='mb-3 flex flex-wrap items-center justify-between gap-2'>
            <Box>
              <Typography variant='subtitle1' fontWeight={700}>
                Traffic Overview
              </Typography>
              <Typography variant='caption' color='text.secondary'>
                Daily redirects and unique visitors ({rangeSubtitle})
              </Typography>
            </Box>
            <DateRangeFilterBar value={dateFilter} onChange={setDateFilter} compact />
          </Box>

          {isLoading ? (
            <Skeleton variant='rounded' height={220} />
          ) : (
            <ClicksLineChart series={data?.daily_series ?? []} />
          )}
        </CardContent>
      </Card>
    </Box>
  )
}
