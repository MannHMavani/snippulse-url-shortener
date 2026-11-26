'use client'

import { useState } from 'react'
import type { FormEvent } from 'react'

import Alert from '@mui/material/Alert'
import Button from '@mui/material/Button'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogTitle from '@mui/material/DialogTitle'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'

import { extractApiErrorMessage } from '@/api/api'
import { isSafeHttpUrl } from '@/utils/urlUtils'
import { useToast } from '@core/hooks/useToast'
import { useCustomDomainMutations } from '@menu/components/domains/hooks/useCustomDomains'
import type { CustomDomainItem } from '@menu/components/domains/types/domainTypes'

interface AddDomainDialogProps {
  open: boolean
  onClose: () => void
  onSuccess: (newDomain: CustomDomainItem) => void
}

export default function AddDomainDialog({ open, onClose, onSuccess }: AddDomainDialogProps) {
  const { showToast } = useToast()
  const { createMutation } = useCustomDomainMutations()

  const [domain, setDomain] = useState('')
  const [rootRedirectUrl, setRootRedirectUrl] = useState('')
  const [custom404Url, setCustom404Url] = useState('')
  const [formError, setFormError] = useState<string | null>(null)

  const handleClose = () => {
    setDomain('')
    setRootRedirectUrl('')
    setCustom404Url('')
    setFormError(null)
    onClose()
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setFormError(null)

    const cleanedDomain = domain.trim().toLowerCase().replace(/\/+$/, '')
    if (!cleanedDomain || !cleanedDomain.includes('.')) {
      setFormError('Please enter a valid fully qualified domain name (e.g. go.brand.com).')
      return
    }

    if (rootRedirectUrl.trim() && !isSafeHttpUrl(rootRedirectUrl.trim())) {
      setFormError('Root redirect URL must be a valid http:// or https:// URL.')
      return
    }

    if (custom404Url.trim() && !isSafeHttpUrl(custom404Url.trim())) {
      setFormError('Custom 404 URL must be a valid http:// or https:// URL.')
      return
    }

    try {
      const created = await createMutation.mutateAsync({
        domain: cleanedDomain,
        root_redirect_url: rootRedirectUrl.trim() || undefined,
        custom_404_url: custom404Url.trim() || undefined
      })
      showToast(`Custom domain ${created.domain} registered.`, 'success')
      handleClose()
      onSuccess(created)
    } catch (err) {
      setFormError(extractApiErrorMessage(err, 'Failed to register custom domain.'))
    }
  }

  return (
    <Dialog open={open} onClose={handleClose} maxWidth='sm' fullWidth>
      <form onSubmit={e => void handleSubmit(e)}>
        <DialogTitle className='font-bold'>Add Custom Domain</DialogTitle>
        <DialogContent className='flex flex-col gap-4 pt-2'>
          <Typography variant='body2' color='text.secondary'>
            Connect a branded domain or subdomain to create professional links (e.g.{' '}
            <code>go.brand.com</code> or <code>link.company.org</code>).
          </Typography>

          <TextField
            required
            fullWidth
            label='Domain / Subdomain'
            placeholder='go.brand.com'
            value={domain}
            onChange={e => setDomain(e.target.value)}
            disabled={createMutation.isPending}
            helperText='Enter the exact hostname you want to use for short links.'
          />

          <TextField
            fullWidth
            label='Root Redirect URL (Optional)'
            placeholder='https://brand.com'
            value={rootRedirectUrl}
            onChange={e => setRootRedirectUrl(e.target.value)}
            disabled={createMutation.isPending}
            helperText='Where visitors are redirected when visiting the naked domain root /.'
          />

          <TextField
            fullWidth
            label='Custom 404 URL (Optional)'
            placeholder='https://brand.com/not-found'
            value={custom404Url}
            onChange={e => setCustom404Url(e.target.value)}
            disabled={createMutation.isPending}
            helperText='Where visitors are redirected when a link does not exist.'
          />

          {formError && (
            <Alert severity='error' className='text-sm'>
              {formError}
            </Alert>
          )}
        </DialogContent>
        <DialogActions className='px-6 pb-4'>
          <Button onClick={handleClose} disabled={createMutation.isPending} color='inherit'>
            Cancel
          </Button>
          <Button type='submit' variant='contained' disabled={createMutation.isPending}>
            {createMutation.isPending ? 'Registering...' : 'Register Domain'}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  )
}
