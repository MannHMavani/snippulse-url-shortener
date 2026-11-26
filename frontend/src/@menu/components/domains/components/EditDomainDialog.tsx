'use client'

import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogTitle from '@mui/material/DialogTitle'
import FormControlLabel from '@mui/material/FormControlLabel'
import Switch from '@mui/material/Switch'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'

import { extractApiErrorMessage } from '@/api/api'
import { isSafeHttpUrl } from '@/utils/urlUtils'
import { useToast } from '@core/hooks/useToast'
import { useCustomDomainMutations } from '@menu/components/domains/hooks/useCustomDomains'
import type { CustomDomainItem } from '@menu/components/domains/types/domainTypes'

interface EditDomainDialogProps {
  open: boolean
  domain: CustomDomainItem | null
  onClose: () => void
}

export default function EditDomainDialog({ open, domain, onClose }: EditDomainDialogProps) {
  const { showToast } = useToast()
  const { updateMutation } = useCustomDomainMutations()

  const [isActive, setIsActive] = useState(true)
  const [rootRedirectUrl, setRootRedirectUrl] = useState('')
  const [custom404Url, setCustom404Url] = useState('')
  const [formError, setFormError] = useState<string | null>(null)

  useEffect(() => {
    if (!open || !domain) return
    setIsActive(domain.is_active)
    setRootRedirectUrl(domain.root_redirect_url || '')
    setCustom404Url(domain.custom_404_url || '')
    setFormError(null)
  }, [open, domain])

  if (!domain) return null

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setFormError(null)

    if (rootRedirectUrl.trim() && !isSafeHttpUrl(rootRedirectUrl.trim())) {
      setFormError('Root redirect URL must be a valid http:// or https:// URL.')
      return
    }

    if (custom404Url.trim() && !isSafeHttpUrl(custom404Url.trim())) {
      setFormError('Custom 404 URL must be a valid http:// or https:// URL.')
      return
    }

    try {
      await updateMutation.mutateAsync({
        domainId: domain.id,
        payload: {
          is_active: isActive,
          root_redirect_url: rootRedirectUrl.trim(),
          custom_404_url: custom404Url.trim()
        }
      })
      showToast(`Domain ${domain.domain} settings updated.`, 'success')
      onClose()
    } catch (err) {
      setFormError(extractApiErrorMessage(err, 'Failed to update domain.'))
    }
  }

  return (
    <Dialog open={open} onClose={onClose} maxWidth='sm' fullWidth>
      <form onSubmit={e => void handleSubmit(e)}>
        <DialogTitle className='font-bold'>Configure Domain: {domain.domain}</DialogTitle>
        <DialogContent className='flex flex-col gap-4 pt-2'>
          <Box className='rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-bg)] p-3.5'>
            <FormControlLabel
              control={
                <Switch
                  checked={isActive}
                  onChange={e => setIsActive(e.target.checked)}
                  color='primary'
                  disabled={updateMutation.isPending}
                />
              }
              label={
                <Box>
                  <Typography variant='subtitle2' fontWeight={600}>
                    {isActive ? 'Domain Active' : 'Domain Paused'}
                  </Typography>
                  <Typography variant='caption' color='text.secondary'>
                    {isActive
                      ? 'Short links on this domain resolve and redirect visitors normally.'
                      : 'All short links on this domain are temporarily suspended.'}
                  </Typography>
                </Box>
              }
            />
          </Box>

          <TextField
            fullWidth
            label='Root Redirect URL (Optional)'
            placeholder='https://brand.com'
            value={rootRedirectUrl}
            onChange={e => setRootRedirectUrl(e.target.value)}
            disabled={updateMutation.isPending}
            helperText='Visitors visiting the bare domain root / will be redirected here.'
          />

          <TextField
            fullWidth
            label='Custom 404 URL (Optional)'
            placeholder='https://brand.com/404'
            value={custom404Url}
            onChange={e => setCustom404Url(e.target.value)}
            disabled={updateMutation.isPending}
            helperText='Visitors requesting non-existent links on this domain will be redirected here.'
          />

          {formError && (
            <Alert severity='error' className='text-sm'>
              {formError}
            </Alert>
          )}
        </DialogContent>
        <DialogActions className='px-6 pb-4'>
          <Button onClick={onClose} disabled={updateMutation.isPending} color='inherit'>
            Cancel
          </Button>
          <Button type='submit' variant='contained' disabled={updateMutation.isPending}>
            {updateMutation.isPending ? 'Saving...' : 'Save Settings'}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  )
}
