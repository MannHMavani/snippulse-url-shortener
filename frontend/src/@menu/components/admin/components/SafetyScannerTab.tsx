'use client'

import { useState } from 'react'

import { Icon } from '@iconify/react/offline'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import Chip from '@mui/material/Chip'
import CircularProgress from '@mui/material/CircularProgress'
import Divider from '@mui/material/Divider'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'

import { useSafetyScan } from '@menu/components/admin/hooks/useAdminModeration'
import type { SafetyScanResponse } from '@menu/components/admin/types/adminTypes'

interface SafetyScannerTabProps {
  safeBrowsingConfigured?: boolean
}

export default function SafetyScannerTab({ safeBrowsingConfigured }: SafetyScannerTabProps) {
  const [urlInput, setUrlInput] = useState('')
  const [scanResult, setScanResult] = useState<SafetyScanResponse | null>(null)

  const scanMutation = useSafetyScan()

  const handleScan = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!urlInput.trim()) return
    setScanResult(null)
    try {
      const res = await scanMutation.mutateAsync({
        url: urlInput.trim(),
        bypass_cache: true
      })
      setScanResult(res)
    } catch {
      // Error handled via scanMutation.isError
    }
  }

  return (
    <Box className='flex flex-col gap-5'>
      {/* Safe Browsing Status Banner */}
      <Card
        sx={{
          border: '1px solid',
          borderColor: safeBrowsingConfigured ? 'success.main' : 'divider',
          bgcolor: safeBrowsingConfigured ? 'success.lighter' : 'background.paper',
          boxShadow: 'none',
          borderRadius: 2.5
        }}
      >
        <CardContent className='flex items-center gap-3 p-4'>
          <Box
            className='flex h-10 w-10 shrink-0 items-center justify-center rounded-xl'
            sx={{
              bgcolor: safeBrowsingConfigured ? 'success.main' : 'action.selected',
              color: safeBrowsingConfigured ? 'white' : 'text.secondary'
            }}
          >
            <Icon
              icon={safeBrowsingConfigured ? 'tabler:shield-check' : 'tabler:alert-triangle'}
              width={22}
            />
          </Box>
          <Box className='flex flex-col gap-0.5'>
            <Typography variant='subtitle2' fontWeight={700}>
              {safeBrowsingConfigured
                ? 'Google Safe Browsing v4 Active'
                : 'Local Threat Engine Only (API Key Not Configured)'}
            </Typography>
            <Typography variant='caption' color='text.secondary'>
              {safeBrowsingConfigured
                ? 'Destination URLs are evaluated against Google Safe Browsing threat databases (Malware, Phishing, Social Engineering) with 1-hour Redis caching.'
                : 'Scanning evaluates syntax, SSRF & private IP loops, and the administrator blocklist. Set SAFE_BROWSING_API_KEY in your backend environment to enable live cloud lookups.'}
            </Typography>
          </Box>
        </CardContent>
      </Card>

      {/* URL Scanner Form */}
      <Card
        sx={{
          border: '1px solid',
          borderColor: 'divider',
          boxShadow: 'none',
          borderRadius: 2.5
        }}
      >
        <CardContent className='flex flex-col gap-4 p-5'>
          <Box>
            <Typography variant='subtitle1' fontWeight={700}>
              On-Demand URL Threat Inspector
            </Typography>
            <Typography variant='caption' color='text.secondary'>
              Inspect any arbitrary URL across SSRF boundaries, custom blocklists, and threat
              intelligence APIs without executing redirections.
            </Typography>
          </Box>

          <Box component='form' onSubmit={handleScan} className='flex gap-2.5'>
            <TextField
              size='small'
              label='Full Destination URL'
              placeholder='https://suspicious-domain.com/login'
              value={urlInput}
              onChange={e => setUrlInput(e.target.value)}
              required
              fullWidth
            />
            <Button
              type='submit'
              variant='contained'
              disabled={scanMutation.isPending || !urlInput.trim()}
              startIcon={
                scanMutation.isPending ? (
                  <CircularProgress size={16} />
                ) : (
                  <Icon icon='tabler:scan' width={16} />
                )
              }
              sx={{ textTransform: 'none', fontWeight: 600, px: 3, whiteSpace: 'nowrap' }}
            >
              Scan URL
            </Button>
          </Box>

          {scanMutation.isError && (
            <Alert severity='error'>
              {(scanMutation.error as Error)?.message || 'Safety scan failed.'}
            </Alert>
          )}

          {/* Result Card */}
          {scanResult && (
            <Box
              className='mt-2 flex flex-col gap-3 rounded-2xl border p-4'
              sx={{
                borderColor: scanResult.safe ? 'success.main' : 'error.main',
                bgcolor: scanResult.safe ? 'action.hover' : 'error.lighter'
              }}
            >
              <Box className='flex items-center justify-between'>
                <Box className='flex items-center gap-2'>
                  <Icon
                    icon={scanResult.safe ? 'tabler:shield-check' : 'tabler:alert-triangle'}
                    width={24}
                    className={scanResult.safe ? 'text-emerald-500' : 'text-red-500'}
                  />
                  <Typography variant='subtitle2' fontWeight={800}>
                    VERDICT: {scanResult.safe ? 'CLEAN / SAFE' : 'THREAT DETECTED'}
                  </Typography>
                </Box>
                <Chip
                  label={scanResult.safe ? 'SAFE' : 'BLOCKED'}
                  color={scanResult.safe ? 'success' : 'error'}
                  size='small'
                  sx={{ fontWeight: 800, fontSize: 11 }}
                />
              </Box>

              <Divider />

              <Box className='grid grid-cols-1 gap-2.5 text-xs sm:grid-cols-2'>
                <Box>
                  <Typography variant='caption' color='text.secondary' display='block'>
                    Target Host
                  </Typography>
                  <Typography variant='body2' fontWeight={700} fontFamily='monospace'>
                    {scanResult.host}
                  </Typography>
                </Box>

                <Box>
                  <Typography variant='caption' color='text.secondary' display='block'>
                    Blocked By
                  </Typography>
                  <Typography variant='body2' fontWeight={600}>
                    {scanResult.blocked_by
                      ? scanResult.blocked_by.replace('_', ' ').toUpperCase()
                      : 'None (Allowed)'}
                  </Typography>
                </Box>

                <Box>
                  <Typography variant='caption' color='text.secondary' display='block'>
                    Threat Categories
                  </Typography>
                  <Box className='mt-0.5 flex flex-wrap gap-1'>
                    {scanResult.threat_types.length > 0 ? (
                      scanResult.threat_types.map(t => (
                        <Chip
                          key={t}
                          label={t}
                          size='small'
                          color='error'
                          sx={{ height: 18, fontSize: 10, fontWeight: 700 }}
                        />
                      ))
                    ) : (
                      <Typography variant='caption' color='text.secondary'>
                        None detected
                      </Typography>
                    )}
                  </Box>
                </Box>

                <Box>
                  <Typography variant='caption' color='text.secondary' display='block'>
                    Safe Browsing Status
                  </Typography>
                  <Typography variant='body2' fontWeight={600}>
                    {scanResult.safe_browsing_status.toUpperCase()}
                  </Typography>
                </Box>
              </Box>

              {scanResult.details && (
                <Box className='mt-1 rounded-lg bg-[var(--code-bg)] p-2 font-mono text-[11px] text-[var(--text-secondary)]'>
                  {scanResult.details}
                </Box>
              )}
            </Box>
          )}
        </CardContent>
      </Card>
    </Box>
  )
}
