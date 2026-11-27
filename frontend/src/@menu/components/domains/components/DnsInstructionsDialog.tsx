'use client'

import { useState } from 'react'

import { Icon } from '@iconify/react/offline'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Chip from '@mui/material/Chip'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogTitle from '@mui/material/DialogTitle'
import IconButton from '@mui/material/IconButton'
import Tooltip from '@mui/material/Tooltip'
import Typography from '@mui/material/Typography'
import { useTheme } from '@mui/material/styles'
import useMediaQuery from '@mui/material/useMediaQuery'

import { extractApiErrorMessage } from '@/api/api'
import { useToast } from '@core/hooks/useToast'
import { useCustomDomainMutations } from '@menu/components/domains/hooks/useCustomDomains'
import type {
  CustomDomainItem,
  VerifyCustomDomainResult
} from '@menu/components/domains/types/domainTypes'

interface DnsInstructionsDialogProps {
  open: boolean
  domain: CustomDomainItem | null
  onClose: () => void
}

export default function DnsInstructionsDialog({
  open,
  domain,
  onClose
}: DnsInstructionsDialogProps) {
  const { showToast } = useToast()
  const { verifyMutation } = useCustomDomainMutations()

  const [copiedField, setCopiedField] = useState<string | null>(null)
  const [verifyResult, setVerifyResult] = useState<VerifyCustomDomainResult | null>(null)
  const [verifyError, setVerifyError] = useState<string | null>(null)

  const theme = useTheme()
  const isMobile = useMediaQuery(theme.breakpoints.down('sm'))

  if (!domain) return null

  const copyToClipboard = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedField(label)
      showToast(`${label} copied to clipboard`, 'success')
      setTimeout(() => setCopiedField(null), 2000)
    } catch {
      showToast('Could not copy to clipboard', 'error')
    }
  }

  const handleVerify = async () => {
    setVerifyError(null)
    setVerifyResult(null)
    try {
      const res = await verifyMutation.mutateAsync(domain.id)
      setVerifyResult(res)
      if (res.verified) {
        showToast('DNS verified successfully! Custom domain is ready.', 'success')
      } else {
        showToast(res.message, 'warning')
      }
    } catch (err) {
      setVerifyError(extractApiErrorMessage(err, 'Verification failed.'))
    }
  }

  return (
    <Dialog open={open} onClose={onClose} maxWidth='md' fullWidth fullScreen={isMobile}>
      <DialogTitle className='flex items-start justify-between gap-2' sx={{ borderBottom: '1px solid', borderColor: 'divider' }}>
        <Box className='flex min-w-0 flex-wrap items-center gap-2'>
          <Typography component='span' variant='h6' fontWeight={700} className='break-all'>
            DNS Configuration: {domain.domain}
          </Typography>
          <Chip
            size='small'
            label={domain.is_verified ? 'Verified' : 'Pending DNS'}
            color={domain.is_verified ? 'success' : 'warning'}
            variant='outlined'
          />
        </Box>
        <IconButton size='small' onClick={onClose} aria-label='close'>
          <Icon icon='tabler:x' width={18} />
        </IconButton>
      </DialogTitle>
      <DialogContent className='flex flex-col gap-5 pt-2'>
        <Typography variant='body2' color='text.secondary'>
          To route branded links through <strong>{domain.domain}</strong>, add the following two
          records in your DNS provider (Cloudflare, Namecheap, Route53, GoDaddy, etc.):
        </Typography>

        {/* Record 1: TXT Verification */}
        <Box className='rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-bg)] p-4'>
          <Box className='mb-2 flex flex-wrap items-center justify-between gap-2'>
            <Typography variant='subtitle2' fontWeight={700} className='flex items-center gap-1.5'>
              <Icon icon='tabler:shield-check' className='text-sky-500' width={18} />
              Record 1: TXT Record (Ownership Verification)
            </Typography>
            {verifyResult && (
              <Chip
                size='small'
                label={verifyResult.txt_verified ? 'TXT Verified' : 'TXT Missing / Mismatched'}
                color={verifyResult.txt_verified ? 'success' : 'error'}
                variant='outlined'
              />
            )}
          </Box>
          <Box className='grid grid-cols-1 gap-3 sm:grid-cols-3'>
            <Box className='min-w-0'>
              <Typography variant='caption' color='text.secondary'>
                Type
              </Typography>
              <Typography variant='body2' fontWeight={600} className='font-mono'>
                TXT
              </Typography>
            </Box>
            <Box className='min-w-0'>
              <Typography variant='caption' color='text.secondary'>
                Host / Name
              </Typography>
              <Box className='flex items-center gap-1'>
                <Typography variant='body2' fontWeight={600} className='break-all font-mono text-xs'>
                  {domain.txt_host}
                </Typography>
                <Tooltip title={copiedField === 'TXT Host' ? 'Copied!' : 'Copy'}>
                  <IconButton
                    size='small'
                    onClick={() => void copyToClipboard(domain.txt_host, 'TXT Host')}
                  >
                    <Icon
                      icon={copiedField === 'TXT Host' ? 'tabler:check' : 'tabler:copy'}
                      width={14}
                    />
                  </IconButton>
                </Tooltip>
              </Box>
            </Box>
            <Box className='min-w-0'>
              <Typography variant='caption' color='text.secondary'>
                Value / Content
              </Typography>
              <Box className='flex items-center gap-1'>
                <Typography variant='body2' fontWeight={600} className='break-all font-mono text-xs'>
                  {domain.txt_value}
                </Typography>
                <Tooltip title={copiedField === 'TXT Value' ? 'Copied!' : 'Copy'}>
                  <IconButton
                    size='small'
                    onClick={() => void copyToClipboard(domain.txt_value, 'TXT Value')}
                  >
                    <Icon
                      icon={copiedField === 'TXT Value' ? 'tabler:check' : 'tabler:copy'}
                      width={14}
                    />
                  </IconButton>
                </Tooltip>
              </Box>
            </Box>
          </Box>
        </Box>

        {/* Record 2: CNAME Routing */}
        <Box className='rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-bg)] p-4'>
          <Box className='mb-2 flex items-center justify-between'>
            <Typography variant='subtitle2' fontWeight={700} className='flex items-center gap-1.5'>
              <Icon icon='tabler:arrows-split' className='text-amber-500' width={18} />
              Record 2: CNAME Record (Traffic Routing)
            </Typography>
            {verifyResult && (
              <Chip
                size='small'
                label={verifyResult.cname_verified ? 'CNAME Verified' : 'CNAME Missing'}
                color={verifyResult.cname_verified ? 'success' : 'error'}
                variant='outlined'
              />
            )}
          </Box>
          <Box className='grid grid-cols-1 gap-3 sm:grid-cols-3'>
            <Box className='min-w-0'>
              <Typography variant='caption' color='text.secondary'>
                Type
              </Typography>
              <Typography variant='body2' fontWeight={600} className='font-mono'>
                CNAME
              </Typography>
            </Box>
            <Box className='min-w-0'>
              <Typography variant='caption' color='text.secondary'>
                Host / Name
              </Typography>
              <Box className='flex items-center gap-1'>
                <Typography variant='body2' fontWeight={600} className='break-all font-mono text-xs'>
                  {domain.domain}
                </Typography>
                <Tooltip title={copiedField === 'CNAME Host' ? 'Copied!' : 'Copy'}>
                  <IconButton
                    size='small'
                    onClick={() => void copyToClipboard(domain.domain, 'CNAME Host')}
                  >
                    <Icon
                      icon={copiedField === 'CNAME Host' ? 'tabler:check' : 'tabler:copy'}
                      width={14}
                    />
                  </IconButton>
                </Tooltip>
              </Box>
            </Box>
            <Box className='min-w-0'>
              <Typography variant='caption' color='text.secondary'>
                Target / Points to
              </Typography>
              <Box className='flex items-center gap-1'>
                <Typography variant='body2' fontWeight={600} className='break-all font-mono text-xs'>
                  {domain.cname_target}
                </Typography>
                <Tooltip title={copiedField === 'CNAME Target' ? 'Copied!' : 'Copy'}>
                  <IconButton
                    size='small'
                    onClick={() => void copyToClipboard(domain.cname_target, 'CNAME Target')}
                  >
                    <Icon
                      icon={copiedField === 'CNAME Target' ? 'tabler:check' : 'tabler:copy'}
                      width={14}
                    />
                  </IconButton>
                </Tooltip>
              </Box>
            </Box>
          </Box>
        </Box>

        {verifyResult && (
          <Alert severity={verifyResult.verified ? 'success' : 'warning'}>
            {verifyResult.message}
          </Alert>
        )}

        {verifyError && <Alert severity='error'>{verifyError}</Alert>}

        {domain.last_check_error && !verifyResult && (
          <Alert severity='warning'>Last check: {domain.last_check_error}</Alert>
        )}
      </DialogContent>
      <DialogActions className='px-6 pb-4'>
        <Button onClick={onClose} color='inherit'>
          Close
        </Button>
        <Button
          variant='contained'
          onClick={() => void handleVerify()}
          disabled={verifyMutation.isPending}
          startIcon={
            verifyMutation.isPending ? (
              <Icon icon='tabler:loader-2' className='animate-spin' width={16} />
            ) : (
              <Icon icon='tabler:refresh' width={16} />
            )
          }
        >
          {verifyMutation.isPending ? 'Checking DNS...' : 'Verify DNS Now'}
        </Button>
      </DialogActions>
    </Dialog>
  )
}
