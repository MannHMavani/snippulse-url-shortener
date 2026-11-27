'use client'

import { useState } from 'react'

import { Icon } from '@iconify/react/offline'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import Chip from '@mui/material/Chip'
import CircularProgress from '@mui/material/CircularProgress'
import Tab from '@mui/material/Tab'
import Tabs from '@mui/material/Tabs'
import Typography from '@mui/material/Typography'

import AbuseQueueTab from '@menu/components/admin/components/AbuseQueueTab'
import BlocklistTab from '@menu/components/admin/components/BlocklistTab'
import SafetyScannerTab from '@menu/components/admin/components/SafetyScannerTab'
import { useAdminOverview } from '@menu/components/admin/hooks/useAdminModeration'
import { useAuth } from '@/hooks/useAuth'

export default function AdminModerationView() {
  const { user, isAuthenticated, isLoading: authLoading } = useAuth()
  const [activeTab, setActiveTab] = useState(0)

  const { data: overview, isLoading: overviewLoading } = useAdminOverview()

  if (authLoading) {
    return (
      <Box className='flex min-h-[400px] items-center justify-center'>
        <CircularProgress size={32} />
      </Box>
    )
  }

  if (!isAuthenticated || !user?.is_admin) {
    return (
      <Box className='flex min-h-[400px] flex-col items-center justify-center gap-3 p-6 text-center'>
        <Box className='flex h-16 w-16 items-center justify-center rounded-2xl bg-red-100 text-red-600 dark:bg-red-950/40 dark:text-red-400'>
          <Icon icon='tabler:ban' width={36} />
        </Box>
        <Typography variant='h5' fontWeight={700}>
          Administrator Access Required
        </Typography>
        <Typography variant='body2' color='text.secondary' sx={{ maxWidth: 460 }}>
          This moderation console is restricted to system administrators. To manage abuse reports
          and the domain blocklist, sign in with an administrator account.
        </Typography>
      </Box>
    )
  }

  return (
    <Box className='flex flex-col gap-6 p-4 sm:p-6'>
      {/* Header */}
      <Box className='flex flex-wrap items-center justify-between gap-3'>
        <Box>
          <Box className='flex items-center gap-2'>
            <Typography variant='h5' fontWeight={800}>
              Abuse & Moderation Console
            </Typography>
            <Chip
              label='Admin'
              size='small'
              color='primary'
              sx={{ height: 20, fontSize: 10, fontWeight: 700 }}
            />
          </Box>
          <Typography variant='body2' color='text.secondary'>
            Triage visitor abuse reports, enforce domain blocklists, and run proactive threat scans.
          </Typography>
        </Box>
      </Box>

      {/* KPI Cards Strip */}
      <Box className='grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4'>
        {/* Open Reports */}
        <Card sx={{ border: '1px solid', borderColor: 'divider', boxShadow: 'none', borderRadius: 2.5 }}>
          <CardContent className='flex items-center justify-between p-4'>
            <Box>
              <Typography variant='caption' color='text.secondary' fontWeight={600}>
                Open Reports
              </Typography>
              <Typography variant='h4' fontWeight={800} color={overview?.open_reports ? 'error.main' : 'text.primary'}>
                {overviewLoading ? '-' : overview?.open_reports ?? 0}
              </Typography>
            </Box>
            <Box
              className='flex h-11 w-11 items-center justify-center rounded-xl'
              sx={{ bgcolor: overview?.open_reports ? 'error.lighter' : 'action.selected', color: overview?.open_reports ? 'error.main' : 'text.secondary' }}
            >
              <Icon icon='tabler:alert-triangle' width={22} />
            </Box>
          </CardContent>
        </Card>

        {/* Resolved Reports */}
        <Card sx={{ border: '1px solid', borderColor: 'divider', boxShadow: 'none', borderRadius: 2.5 }}>
          <CardContent className='flex items-center justify-between p-4'>
            <Box>
              <Typography variant='caption' color='text.secondary' fontWeight={600}>
                Resolved Reports
              </Typography>
              <Typography variant='h4' fontWeight={800} color='success.main'>
                {overviewLoading ? '-' : overview?.resolved_reports ?? 0}
              </Typography>
            </Box>
            <Box className='flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600 dark:bg-emerald-950/40 dark:text-emerald-400'>
              <Icon icon='tabler:shield-check' width={22} />
            </Box>
          </CardContent>
        </Card>

        {/* Blocked Domains */}
        <Card sx={{ border: '1px solid', borderColor: 'divider', boxShadow: 'none', borderRadius: 2.5 }}>
          <CardContent className='flex items-center justify-between p-4'>
            <Box>
              <Typography variant='caption' color='text.secondary' fontWeight={600}>
                Blocked Domains
              </Typography>
              <Typography variant='h4' fontWeight={800} color='primary.main'>
                {overviewLoading ? '-' : overview?.blocked_domains_count ?? 0}
              </Typography>
            </Box>
            <Box className='flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-950/40 dark:text-indigo-400'>
              <Icon icon='tabler:ban' width={22} />
            </Box>
          </CardContent>
        </Card>

        {/* Threat Engine Status */}
        <Card sx={{ border: '1px solid', borderColor: 'divider', boxShadow: 'none', borderRadius: 2.5 }}>
          <CardContent className='flex items-center justify-between p-4'>
            <Box>
              <Typography variant='caption' color='text.secondary' fontWeight={600}>
                Threat Engine
              </Typography>
              <Typography variant='subtitle2' fontWeight={800} sx={{ mt: 0.5 }}>
                {overview?.safe_browsing_configured ? 'Safe Browsing Active' : 'Local Rules Only'}
              </Typography>
            </Box>
            <Box
              className='flex h-11 w-11 items-center justify-center rounded-xl'
              sx={{
                bgcolor: overview?.safe_browsing_configured ? 'success.lighter' : 'warning.lighter',
                color: overview?.safe_browsing_configured ? 'success.main' : 'warning.main'
              }}
            >
              <Icon icon={overview?.safe_browsing_configured ? 'tabler:shield-check' : 'tabler:alert-triangle'} width={22} />
            </Box>
          </CardContent>
        </Card>
      </Box>

      {/* Navigation Tabs */}
      <Box sx={{ borderBottom: 1, borderColor: 'divider' }}>
        <Tabs
          value={activeTab}
          onChange={(_, val) => setActiveTab(val)}
          variant='scrollable'
          scrollButtons='auto'
          allowScrollButtonsMobile
          sx={{
            '& .MuiTab-root': {
              textTransform: 'none',
              fontWeight: 600,
              fontSize: 14,
              minHeight: 44
            }
          }}
        >
          <Tab
            icon={<Icon icon='tabler:flag' width={18} />}
            iconPosition='start'
            label={`Abuse Queue (${overview?.open_reports ?? 0})`}
          />
          <Tab
            icon={<Icon icon='tabler:ban' width={18} />}
            iconPosition='start'
            label={`Domain Blocklist (${overview?.blocked_domains_count ?? 0})`}
          />
          <Tab
            icon={<Icon icon='tabler:scan' width={18} />}
            iconPosition='start'
            label='URL Threat Scanner'
          />
        </Tabs>
      </Box>

      {/* Tab Panels */}
      {activeTab === 0 && <AbuseQueueTab />}
      {activeTab === 1 && <BlocklistTab />}
      {activeTab === 2 && (
        <SafetyScannerTab safeBrowsingConfigured={overview?.safe_browsing_configured} />
      )}
    </Box>
  )
}
