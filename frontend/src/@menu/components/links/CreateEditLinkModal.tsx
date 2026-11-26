'use client'

import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Collapse from '@mui/material/Collapse'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogTitle from '@mui/material/DialogTitle'
import FormControl from '@mui/material/FormControl'
import FormControlLabel from '@mui/material/FormControlLabel'
import InputLabel from '@mui/material/InputLabel'
import MenuItem from '@mui/material/MenuItem'
import Select from '@mui/material/Select'
import Switch from '@mui/material/Switch'
import TextField from '@mui/material/TextField'

import { extractApiErrorMessage } from '@/api/api'
import { appendUtmParams, validateClientUrl } from '@/utils/urlUtils'
import DateTimePickerField from '@core/components/DateTimePickerField'
import { useToast } from '@core/hooks/useToast'
import { useCustomDomainsList } from '@menu/components/domains/hooks/useCustomDomains'
import { useLinkMutations } from '@menu/components/links/hooks/useLinks'
import type { ShortUrlItem } from '@menu/components/links/types/linkTypes'

interface CreateEditLinkModalProps {
  open: boolean
  onClose: () => void
  editingLink: ShortUrlItem | null
}

function toDatetimeLocalValue(iso: string | null): string {
  if (!iso) return ''
  const dt = new Date(iso)
  if (Number.isNaN(dt.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}T${pad(dt.getHours())}:${pad(dt.getMinutes())}`
}

export default function CreateEditLinkModal({
  open,
  onClose,
  editingLink
}: CreateEditLinkModalProps) {
  const { showToast } = useToast()
  const { createMutation, updateMutation } = useLinkMutations()
  const { data: customDomains } = useCustomDomainsList(true, { enabled: open && !editingLink })

  const [domainId, setDomainId] = useState<number | ''>('')
  const [originalUrl, setOriginalUrl] = useState('')
  const [title, setTitle] = useState('')
  const [customAlias, setCustomAlias] = useState('')
  const [activatesAt, setActivatesAt] = useState('')
  const [expiresAt, setExpiresAt] = useState('')
  const [maxClicks, setMaxClicks] = useState('')
  const [isActive, setIsActive] = useState(true)
  const [showUtm, setShowUtm] = useState(false)
  const [utmSource, setUtmSource] = useState('')
  const [utmMedium, setUtmMedium] = useState('')
  const [utmCampaign, setUtmCampaign] = useState('')
  const [formError, setFormError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    setFormError(null)
    setShowUtm(false)
    setUtmSource('')
    setUtmMedium('')
    setUtmCampaign('')
    if (editingLink) {
      setDomainId(editingLink.domain_id ?? '')
      setOriginalUrl(editingLink.original_url)
      setTitle(editingLink.title || '')
      setCustomAlias(editingLink.short_code)
      setActivatesAt(toDatetimeLocalValue(editingLink.activates_at))
      setExpiresAt(toDatetimeLocalValue(editingLink.expires_at))
      setMaxClicks(editingLink.max_clicks !== null ? String(editingLink.max_clicks) : '')
      setIsActive(editingLink.is_active)
    } else {
      setDomainId('')
      setOriginalUrl('')
      setTitle('')
      setCustomAlias('')
      setActivatesAt('')
      setExpiresAt('')
      setMaxClicks('')
      setIsActive(true)
    }
  }, [open, editingLink])

  const busy = createMutation.isPending || updateMutation.isPending

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setFormError(null)

    const urlErr = validateClientUrl(originalUrl)
    if (urlErr) {
      setFormError(urlErr)
      return
    }

    const finalDestination = appendUtmParams(originalUrl, {
      utm_source: utmSource,
      utm_medium: utmMedium,
      utm_campaign: utmCampaign
    })

    let parsedClicks: number | undefined
    if (maxClicks.trim()) {
      const n = Number.parseInt(maxClicks, 10)
      if (!Number.isFinite(n) || n < 1) {
        setFormError('Max clicks must be a positive integer.')
        return
      }
      parsedClicks = n
    }

    try {
      if (editingLink) {
        await updateMutation.mutateAsync({
          linkId: editingLink.id,
          payload: {
            original_url: finalDestination,
            title: title.trim() || undefined,
            is_active: isActive,
            activates_at: activatesAt ? new Date(activatesAt).toISOString() : undefined,
            clear_activates_at: Boolean(editingLink.activates_at && !activatesAt),
            expires_at: expiresAt ? new Date(expiresAt).toISOString() : undefined,
            clear_expires_at: Boolean(editingLink.expires_at && !expiresAt),
            max_clicks: parsedClicks,
            clear_max_clicks: Boolean(editingLink.max_clicks !== null && !maxClicks.trim())
          }
        })
        showToast('Short link updated.', 'success')
      } else {
        await createMutation.mutateAsync({
          original_url: finalDestination,
          domain_id: domainId ? Number(domainId) : undefined,
          custom_alias: customAlias.trim() || undefined,
          title: title.trim() || undefined,
          activates_at: activatesAt ? new Date(activatesAt).toISOString() : undefined,
          expires_at: expiresAt ? new Date(expiresAt).toISOString() : undefined,
          max_clicks: parsedClicks
        })
        showToast('Short link created.', 'success')
      }
      onClose()
    } catch (err) {
      setFormError(extractApiErrorMessage(err, 'Failed to save link.'))
    }
  }

  return (
    <Dialog open={open} onClose={onClose} maxWidth='sm' fullWidth>
      <form onSubmit={e => void handleSubmit(e)}>
        <DialogTitle>{editingLink ? 'Edit Short Link' : 'Create Short Link'}</DialogTitle>
        <DialogContent className='flex flex-col gap-4 pt-2'>
          <TextField
            required
            fullWidth
            label='Destination URL'
            placeholder='https://example.com/landing'
            value={originalUrl}
            onChange={e => setOriginalUrl(e.target.value)}
          />

          <Box>
            <Button
              type='button'
              size='small'
              color='inherit'
              onClick={() => setShowUtm(prev => !prev)}
            >
              {showUtm ? 'Hide UTM Parameters' : '+ Append UTM Parameters'}
            </Button>
            <Collapse in={showUtm}>
              <Box className='mt-2 grid grid-cols-1 gap-2 sm:grid-cols-3'>
                <TextField
                  label='utm_source'
                  value={utmSource}
                  onChange={e => setUtmSource(e.target.value)}
                />
                <TextField
                  label='utm_medium'
                  value={utmMedium}
                  onChange={e => setUtmMedium(e.target.value)}
                />
                <TextField
                  label='utm_campaign'
                  value={utmCampaign}
                  onChange={e => setUtmCampaign(e.target.value)}
                />
              </Box>
            </Collapse>
          </Box>

          <TextField
            fullWidth
            label='Title / Note (optional)'
            placeholder='Marketing banner'
            value={title}
            onChange={e => setTitle(e.target.value)}
          />
          {!editingLink && customDomains && customDomains.length > 0 && (
            <FormControl fullWidth size='small'>
              <InputLabel id='domain-select-label'>Domain</InputLabel>
              <Select
                labelId='domain-select-label'
                label='Domain'
                value={domainId}
                onChange={e => setDomainId(e.target.value as number | '')}
              >
                <MenuItem value=''>Default Domain (snippulse.com)</MenuItem>
                {customDomains.map(d => (
                  <MenuItem key={d.id} value={d.id}>
                    {d.domain}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          )}

          {!editingLink && (
            <TextField
              fullWidth
              label='Custom Alias (optional)'
              placeholder='spring-sale'
              value={customAlias}
              onChange={e => setCustomAlias(e.target.value)}
              helperText='3-50 lowercase letters, numbers, or hyphens'
            />
          )}
          <Box className='grid grid-cols-1 gap-3 sm:grid-cols-2'>
            <DateTimePickerField
              label='Starts At (optional)'
              value={activatesAt}
              onChange={setActivatesAt}
            />
            <DateTimePickerField
              label='Expires At (optional)'
              value={expiresAt}
              onChange={setExpiresAt}
              disablePast={!editingLink}
            />
          </Box>
          <TextField
            fullWidth
            type='number'
            label='Max Clicks (optional)'
            inputProps={{ min: 1 }}
            value={maxClicks}
            onChange={e => setMaxClicks(e.target.value)}
          />
          {editingLink && (
            <FormControlLabel
              control={
                <Switch
                  checked={isActive}
                  onChange={e => setIsActive(e.target.checked)}
                />
              }
              label={isActive ? 'Link is active' : 'Link is paused'}
            />
          )}
          {formError && <Alert severity='error'>{formError}</Alert>}
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose} color='inherit' disabled={busy}>
            Cancel
          </Button>
          <Button type='submit' variant='contained' disabled={busy}>
            {busy ? 'Saving...' : editingLink ? 'Save Changes' : 'Create Link'}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  )
}
