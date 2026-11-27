'use client'

import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

import { Icon } from '@iconify/react/offline'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Chip from '@mui/material/Chip'
import Collapse from '@mui/material/Collapse'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogTitle from '@mui/material/DialogTitle'
import FormControl from '@mui/material/FormControl'
import FormControlLabel from '@mui/material/FormControlLabel'
import IconButton from '@mui/material/IconButton'
import InputAdornment from '@mui/material/InputAdornment'
import InputLabel from '@mui/material/InputLabel'
import MenuItem from '@mui/material/MenuItem'
import Select from '@mui/material/Select'
import Switch from '@mui/material/Switch'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'

import { fetchUrlMetadataAction } from '@/api-actions/linkActions'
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

  // UTM parameters
  const [showUtm, setShowUtm] = useState(false)
  const [utmSource, setUtmSource] = useState('')
  const [utmMedium, setUtmMedium] = useState('')
  const [utmCampaign, setUtmCampaign] = useState('')

  // Tier 1: Security & Burn
  const [showSecurity, setShowSecurity] = useState(false)
  const [password, setPassword] = useState('')
  const [showPasswordText, setShowPasswordText] = useState(false)
  const [clearPassword, setClearPassword] = useState(false)
  const [isOneTime, setIsOneTime] = useState(false)

  // Tier 1: Social Preview (Open Graph)
  const [showSocial, setShowSocial] = useState(false)
  const [ogTitle, setOgTitle] = useState('')
  const [ogDescription, setOgDescription] = useState('')
  const [ogImageUrl, setOgImageUrl] = useState('')
  const [fetchingMetadata, setFetchingMetadata] = useState(false)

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

      // Tier 1 fields
      setIsOneTime(Boolean(editingLink.is_one_time))
      setPassword('')
      setShowPasswordText(false)
      setClearPassword(false)
      setOgTitle(editingLink.og_title || '')
      setOgDescription(editingLink.og_description || '')
      setOgImageUrl(editingLink.og_image_url || '')
      setShowSecurity(Boolean(editingLink.has_password || editingLink.is_one_time))
      setShowSocial(Boolean(editingLink.og_title || editingLink.og_description || editingLink.og_image_url))
    } else {
      setDomainId('')
      setOriginalUrl('')
      setTitle('')
      setCustomAlias('')
      setActivatesAt('')
      setExpiresAt('')
      setMaxClicks('')
      setIsActive(true)

      // Tier 1 fields
      setIsOneTime(false)
      setPassword('')
      setShowPasswordText(false)
      setClearPassword(false)
      setOgTitle('')
      setOgDescription('')
      setOgImageUrl('')
      setShowSecurity(false)
      setShowSocial(false)
    }
  }, [open, editingLink])

  const busy = createMutation.isPending || updateMutation.isPending

  const handleFetchMetadata = async () => {
    if (!originalUrl.trim()) {
      setFormError('Please enter a destination URL before fetching metadata.')
      return
    }
    const err = validateClientUrl(originalUrl)
    if (err) {
      setFormError(err)
      return
    }

    setFetchingMetadata(true)
    setFormError(null)
    try {
      const meta = await fetchUrlMetadataAction(originalUrl.trim())
      if (meta.og_title && !ogTitle) setOgTitle(meta.og_title)
      if (meta.og_description && !ogDescription) setOgDescription(meta.og_description)
      if (meta.og_image_url && !ogImageUrl) setOgImageUrl(meta.og_image_url)
      setShowSocial(true)
      showToast('Metadata fetched from destination URL.', 'success')
    } catch (e) {
      showToast(extractApiErrorMessage(e, 'Could not fetch metadata from destination.'), 'warning')
    } finally {
      setFetchingMetadata(false)
    }
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setFormError(null)

    const urlErr = validateClientUrl(originalUrl)
    if (urlErr) {
      setFormError(urlErr)
      return
    }

    if (password.trim() && (password.trim().length < 4 || password.trim().length > 128)) {
      setFormError('Passphrase must be between 4 and 128 characters.')
      return
    }

    const finalDestination = appendUtmParams(originalUrl, {
      utm_source: utmSource,
      utm_medium: utmMedium,
      utm_campaign: utmCampaign
    })

    let parsedClicks: number | undefined
    if (isOneTime) {
      parsedClicks = 1
    } else if (maxClicks.trim()) {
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
            clear_max_clicks: Boolean(editingLink.max_clicks !== null && !maxClicks.trim() && !isOneTime),
            password: password.trim() || undefined,
            clear_password: clearPassword,
            is_one_time: isOneTime,
            og_title: ogTitle.trim() || undefined,
            clear_og_title: Boolean(editingLink.og_title && !ogTitle.trim()),
            og_description: ogDescription.trim() || undefined,
            clear_og_description: Boolean(editingLink.og_description && !ogDescription.trim()),
            og_image_url: ogImageUrl.trim() || undefined,
            clear_og_image_url: Boolean(editingLink.og_image_url && !ogImageUrl.trim())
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
          max_clicks: parsedClicks,
          password: password.trim() || undefined,
          is_one_time: isOneTime,
          og_title: ogTitle.trim() || undefined,
          og_description: ogDescription.trim() || undefined,
          og_image_url: ogImageUrl.trim() || undefined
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

          {/* UTM Parameters Toggle */}
          <Box>
            <Button
              type='button'
              size='small'
              color='inherit'
              onClick={() => setShowUtm(prev => !prev)}
              startIcon={<Icon icon='tabler:variable' width={16} />}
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
            value={isOneTime ? '1' : maxClicks}
            disabled={isOneTime}
            helperText={isOneTime ? 'Locked to 1 for One-Time / Burn link' : undefined}
            onChange={e => setMaxClicks(e.target.value)}
          />

          {/* Tier 1: Security & Burn Protection */}
          <Box className='rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3'>
            <Box className='flex items-center justify-between'>
              <Box className='flex items-center gap-2'>
                <Icon icon='tabler:shield-lock' width={18} className='text-[var(--accent-text)]' />
                <Typography variant='subtitle2' fontWeight={600}>
                  Security & Burn Protection
                </Typography>
                {(isOneTime || editingLink?.has_password || password) && (
                  <Chip label='Active' size='small' color='primary' sx={{ height: 20, fontSize: '0.68rem' }} />
                )}
              </Box>
              <Button
                type='button'
                size='small'
                color='inherit'
                onClick={() => setShowSecurity(prev => !prev)}
              >
                {showSecurity ? 'Hide' : 'Configure'}
              </Button>
            </Box>

            <Collapse in={showSecurity}>
              <Box className='mt-3 flex flex-col gap-3'>
                <FormControlLabel
                  control={
                    <Switch
                      checked={isOneTime}
                      onChange={e => {
                        const checked = e.target.checked
                        setIsOneTime(checked)
                        if (checked) setMaxClicks('1')
                      }}
                    />
                  }
                  label={
                    <Box>
                      <Typography variant='body2' fontWeight={600}>
                        One-Time / Burn Link
                      </Typography>
                      <Typography variant='caption' color='text.secondary'>
                        Requires visitor confirmation before 302 redirect. Automatically expires after 1 successful visit with immunity from messaging bot previews.
                      </Typography>
                    </Box>
                  }
                />

                {editingLink?.has_password && !clearPassword && !password ? (
                  <Box className='flex items-center justify-between rounded-lg border border-[var(--border-hairline)] p-2.5'>
                    <Box className='flex items-center gap-2'>
                      <Icon icon='tabler:lock' width={16} className='text-amber-500' />
                      <Typography variant='body2' fontWeight={600}>
                        Currently Password-Protected
                      </Typography>
                    </Box>
                    <Box className='flex gap-1'>
                      <Button
                        size='small'
                        variant='outlined'
                        onClick={() => setPassword(' ')} // triggers edit state
                      >
                        Change
                      </Button>
                      <Button
                        size='small'
                        color='error'
                        onClick={() => setClearPassword(true)}
                      >
                        Remove
                      </Button>
                    </Box>
                  </Box>
                ) : (
                  <Box>
                    <TextField
                      fullWidth
                      label='Passphrase (optional)'
                      placeholder='Secret passphrase to unlock link'
                      type={showPasswordText ? 'text' : 'password'}
                      value={password === ' ' ? '' : password}
                      onChange={e => setPassword(e.target.value)}
                      helperText='4–128 characters. Visitors see an unlock screen before being redirected.'
                      InputProps={{
                        endAdornment: (
                          <InputAdornment position='end'>
                            <IconButton
                              size='small'
                              onClick={() => setShowPasswordText(prev => !prev)}
                              edge='end'
                            >
                              <Icon icon={showPasswordText ? 'tabler:eye-off' : 'tabler:eye'} width={18} />
                            </IconButton>
                          </InputAdornment>
                        )
                      }}
                    />
                    {editingLink?.has_password && clearPassword && (
                      <Typography variant='caption' color='error.main' className='mt-1 block'>
                        Password protection will be removed on save.
                      </Typography>
                    )}
                  </Box>
                )}
              </Box>
            </Collapse>
          </Box>

          {/* Tier 1: Social Media Preview (Open Graph) */}
          <Box className='rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3'>
            <Box className='flex items-center justify-between'>
              <Box className='flex items-center gap-2'>
                <Icon icon='tabler:share' width={18} className='text-[var(--accent-text)]' />
                <Typography variant='subtitle2' fontWeight={600}>
                  Social Preview (Open Graph)
                </Typography>
                {(ogTitle || ogDescription || ogImageUrl) && (
                  <Chip label='Custom OG' size='small' color='info' sx={{ height: 20, fontSize: '0.68rem' }} />
                )}
              </Box>
              <Button
                type='button'
                size='small'
                color='inherit'
                onClick={() => setShowSocial(prev => !prev)}
              >
                {showSocial ? 'Hide' : 'Configure'}
              </Button>
            </Box>

            <Collapse in={showSocial}>
              <Box className='mt-3 flex flex-col gap-3'>
                <Box className='flex justify-between items-center'>
                  <Typography variant='caption' color='text.secondary'>
                    Custom cards displayed when link is shared in WhatsApp, iMessage, Slack, or Twitter.
                  </Typography>
                  <Button
                    size='small'
                    variant='outlined'
                    disabled={fetchingMetadata || !originalUrl.trim()}
                    onClick={() => void handleFetchMetadata()}
                    startIcon={<Icon icon='tabler:world-download' width={15} />}
                  >
                    {fetchingMetadata ? 'Fetching...' : 'Fetch from URL'}
                  </Button>
                </Box>

                <TextField
                  fullWidth
                  label='Preview Title (optional)'
                  placeholder='Special Launch Offer'
                  inputProps={{ maxLength: 120 }}
                  value={ogTitle}
                  onChange={e => setOgTitle(e.target.value)}
                />

                <TextField
                  fullWidth
                  multiline
                  rows={2}
                  label='Preview Description (optional)'
                  placeholder='Get 50% off during our limited-time seasonal promo.'
                  inputProps={{ maxLength: 300 }}
                  value={ogDescription}
                  onChange={e => setOgDescription(e.target.value)}
                />

                <TextField
                  fullWidth
                  label='Preview Image URL (optional)'
                  placeholder='https://example.com/banner.jpg'
                  inputProps={{ maxLength: 2048 }}
                  value={ogImageUrl}
                  onChange={e => setOgImageUrl(e.target.value)}
                />

                {/* Card Live Preview */}
                {(ogTitle || ogDescription || ogImageUrl) && (
                  <Box className='mt-1 overflow-hidden rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)]'>
                    {ogImageUrl && (
                      <Box
                        component='img'
                        src={ogImageUrl}
                        alt='OG Preview'
                        className='h-32 w-full object-cover'
                        onError={e => {
                          // Hide broken preview images
                          ;(e.target as HTMLElement).style.display = 'none'
                        }}
                      />
                    )}
                    <Box className='p-3'>
                      <Typography variant='caption' color='text.secondary' className='uppercase'>
                        Card Preview
                      </Typography>
                      {ogTitle && (
                        <Typography variant='subtitle2' fontWeight={700} noWrap>
                          {ogTitle}
                        </Typography>
                      )}
                      {ogDescription && (
                        <Typography variant='caption' color='text.secondary' className='line-clamp-2 block'>
                          {ogDescription}
                        </Typography>
                      )}
                    </Box>
                  </Box>
                )}
              </Box>
            </Collapse>
          </Box>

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
