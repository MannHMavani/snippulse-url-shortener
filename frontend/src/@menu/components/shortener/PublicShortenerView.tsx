'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'

import Link from 'next/link'

import { Icon } from '@iconify/react/offline'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import Chip from '@mui/material/Chip'
import FormControl from '@mui/material/FormControl'
import FormControlLabel from '@mui/material/FormControlLabel'
import Grid from '@mui/material/Grid'
import IconButton from '@mui/material/IconButton'
import InputAdornment from '@mui/material/InputAdornment'
import InputLabel from '@mui/material/InputLabel'
import MenuItem from '@mui/material/MenuItem'
import Select from '@mui/material/Select'
import Switch from '@mui/material/Switch'
import TextField from '@mui/material/TextField'
import Tooltip from '@mui/material/Tooltip'
import Typography from '@mui/material/Typography'
import QRCode from 'qrcode'

import { extractApiErrorMessage } from '@/api/api'
import {
  claimAnonymousLinksAction,
  createShortLinkAction,
  fetchUrlMetadataAction
} from '@/api-actions/linkActions'
import { useAuth } from '@/hooks/useAuth'
import { formatDateTime, formatRelativeTime } from '@/utils/formatters'
import {
  loadGuestRecentLinks,
  removeClaimedGuestLinks,
  saveGuestRecentLink
} from '@/utils/guestLinks'
import type { GuestRecentLink } from '@/utils/guestLinks'
import {
  appendUtmParams,
  isSafeHttpUrl,
  truncateDisplayUrl,
  validateClientUrl
} from '@/utils/urlUtils'
import GoogleAuthButton from '@components/auth/GoogleAuthButton'
import Footer from '@components/layout/Footer'
import Navbar from '@components/layout/Navbar'
import DateTimePickerField from '@core/components/DateTimePickerField'
import { useToast } from '@core/hooks/useToast'
import VerticalLayout from '@layouts/VerticalLayout'
import { useCustomDomainsList } from '@menu/components/domains/hooks/useCustomDomains'
import type { CreatedLinkResult } from '@menu/components/links/types/linkTypes'
import QrCodeModal from '@menu/components/shortener/QrCodeModal'

type ComposerTab = 'quick' | 'utm' | 'advanced'

const COMPOSER_TABS: Array<{ id: ComposerTab; label: string; icon: string }> = [
  { id: 'quick', label: 'Quick Link', icon: 'tabler:bolt' },
  { id: 'utm', label: 'UTM Builder', icon: 'tabler:tag' },
  { id: 'advanced', label: 'Alias & Schedule', icon: 'tabler:adjustments' }
]

export default function PublicShortenerView() {
  const { isAuthenticated } = useAuth()
  const { showToast } = useToast()
  const { data: customDomains } = useCustomDomainsList(true, { enabled: isAuthenticated })

  const inlineQrRef = useRef<HTMLCanvasElement | null>(null)
  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const [composerTab, setComposerTab] = useState<ComposerTab>('quick')
  const [domainId, setDomainId] = useState<number | ''>('')
  const [originalUrl, setOriginalUrl] = useState('')
  const [customAlias, setCustomAlias] = useState('')
  const [title, setTitle] = useState('')
  const [activatesAt, setActivatesAt] = useState('')
  const [expiresAt, setExpiresAt] = useState('')
  const [maxClicks, setMaxClicks] = useState('')
  const [utmSource, setUtmSource] = useState('')
  const [utmMedium, setUtmMedium] = useState('')
  const [utmCampaign, setUtmCampaign] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [isOneTime, setIsOneTime] = useState(false)
  const [ogTitle, setOgTitle] = useState('')
  const [ogDescription, setOgDescription] = useState('')
  const [ogImageUrl, setOgImageUrl] = useState('')
  const [fetchingMetadata, setFetchingMetadata] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [claiming, setClaiming] = useState(false)
  const [copiedKey, setCopiedKey] = useState<string | null>(null)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [result, setResult] = useState<CreatedLinkResult | null>(null)
  const [qrTarget, setQrTarget] = useState<{
    shortCode: string
    shortUrl: string
    id?: number | null
  } | null>(null)
  const [recentLinks, setRecentLinks] = useState<GuestRecentLink[]>([])

  useEffect(() => {
    setRecentLinks(loadGuestRecentLinks())
    return () => {
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current)
    }
  }, [])

  useEffect(() => {
    if (!result || !inlineQrRef.current || !isSafeHttpUrl(result.short_url)) return
    QRCode.toCanvas(inlineQrRef.current, result.short_url, {
      width: 112,
      margin: 1,
      errorCorrectionLevel: 'M',
      color: {
        dark: '#141413',
        light: '#FFFFFF'
      }
    }).catch(() => {
      // Ignore inline preview failure; full QR Studio dialog handles fallback.
    })
  }, [result])

  const destinationHost = useMemo(() => {
    if (!isSafeHttpUrl(originalUrl)) return null
    try {
      return new URL(originalUrl.trim()).hostname
    } catch {
      return null
    }
  }, [originalUrl])

  const claimableLinks = recentLinks.filter(item => Boolean(item.claim_token))

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setErrorMsg(null)

    const validationError = validateClientUrl(originalUrl)
    if (validationError) {
      setErrorMsg(validationError)
      return
    }

    const finalDestination = appendUtmParams(originalUrl, {
      utm_source: utmSource,
      utm_medium: utmMedium,
      utm_campaign: utmCampaign
    })

    setSubmitting(true)
    try {
      const payload: Parameters<typeof createShortLinkAction>[0] = {
        original_url: finalDestination
      }

      if (isAuthenticated) {
        if (password.trim() && (password.trim().length < 4 || password.trim().length > 128)) {
          setErrorMsg('Passphrase must be between 4 and 128 characters.')
          setSubmitting(false)
          return
        }
        if (domainId) payload.domain_id = Number(domainId)
        if (customAlias.trim()) payload.custom_alias = customAlias.trim()
        if (title.trim()) payload.title = title.trim()
        if (activatesAt) payload.activates_at = new Date(activatesAt).toISOString()
        if (expiresAt) payload.expires_at = new Date(expiresAt).toISOString()
        if (isOneTime) {
          payload.is_one_time = true
          payload.max_clicks = 1
        } else if (maxClicks.trim()) {
          const parsedMax = Number.parseInt(maxClicks, 10)
          if (!Number.isFinite(parsedMax) || parsedMax < 1) {
            setErrorMsg('Max clicks must be a positive whole number.')
            setSubmitting(false)
            return
          }
          payload.max_clicks = parsedMax
        }
        if (password.trim()) payload.password = password.trim()
        if (ogTitle.trim()) payload.og_title = ogTitle.trim()
        if (ogDescription.trim()) payload.og_description = ogDescription.trim()
        if (ogImageUrl.trim()) payload.og_image_url = ogImageUrl.trim()
      }

      const created = await createShortLinkAction(payload)
      setResult(created)
      if (!isAuthenticated) {
        const updated = saveGuestRecentLink({
          short_code: created.short_code,
          short_url: created.short_url,
          original_url: created.original_url,
          claim_token: created.claim_token,
          created_at: created.created_at
        })
        setRecentLinks(updated)
      }
      setCustomAlias('')
      setDomainId('')
      setTitle('')
      setActivatesAt('')
      setExpiresAt('')
      setMaxClicks('')
      setUtmSource('')
      setUtmMedium('')
      setUtmCampaign('')
      setPassword('')
      setShowPassword(false)
      setIsOneTime(false)
      setOgTitle('')
      setOgDescription('')
      setOgImageUrl('')
      showToast('Short link ready to share.', 'success')
    } catch (err) {
      setErrorMsg(extractApiErrorMessage(err, 'Could not shorten URL.'))
    } finally {
      setSubmitting(false)
    }
  }

  const handleFetchMetadata = async () => {
    if (!originalUrl.trim()) {
      setErrorMsg('Please enter a destination URL before fetching metadata.')
      return
    }
    const err = validateClientUrl(originalUrl)
    if (err) {
      setErrorMsg(err)
      return
    }
    setFetchingMetadata(true)
    setErrorMsg(null)
    try {
      const meta = await fetchUrlMetadataAction(originalUrl.trim())
      if (meta.og_title && !ogTitle) setOgTitle(meta.og_title)
      if (meta.og_description && !ogDescription) setOgDescription(meta.og_description)
      if (meta.og_image_url && !ogImageUrl) setOgImageUrl(meta.og_image_url)
      showToast('Metadata fetched from destination URL.', 'success')
    } catch (e) {
      showToast(extractApiErrorMessage(e, 'Could not fetch metadata from destination.'), 'warning')
    } finally {
      setFetchingMetadata(false)
    }
  }

  const handleClaimRecent = async () => {
    if (claimableLinks.length === 0) return
    setClaiming(true)
    try {
      const res = await claimAnonymousLinksAction({
        claims: claimableLinks.map(item => ({
          short_code: item.short_code,
          claim_token: item.claim_token as string
        }))
      })
      setRecentLinks(removeClaimedGuestLinks(res.claimed_codes))
      showToast(`Claimed ${res.claimed_count} link(s) to your account.`, 'success')
    } catch (err) {
      showToast(extractApiErrorMessage(err, 'Unable to claim recent links.'), 'error')
    } finally {
      setClaiming(false)
    }
  }

  const handleCopy = async (url: string, key: string) => {
    try {
      await navigator.clipboard.writeText(url)
      setCopiedKey(key)
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current)
      copyTimerRef.current = setTimeout(() => setCopiedKey(null), 2000)
      showToast('Copied short URL to clipboard.', 'success')
    } catch {
      showToast('Clipboard access unavailable. Please copy manually.', 'warning')
    }
  }

  const mainBody = (
    <Box
      className={
        isAuthenticated
          ? 'mx-auto flex w-full max-w-5xl flex-col gap-8 py-0'
          : 'mx-auto flex w-full max-w-5xl flex-1 flex-col gap-10 px-4 py-10 sm:px-6 sm:py-14'
      }
    >
      <Box className='mx-auto max-w-2xl text-center'>
        <Chip
          icon={<Icon icon='tabler:shield-check' width={15} />}
          label='SSRF-HARDENED · INSTANT QR · PRIVACY TELEMETRY'
          variant='outlined'
          size='small'
          sx={{
            mb: 2.5,
            fontFamily: 'monospace',
            fontSize: '0.7rem',
            letterSpacing: '0.04em',
            fontWeight: 600
          }}
        />
        <Typography
          variant='h2'
          className='editorial-serif mb-3'
          color='text.primary'
          sx={{ fontSize: { xs: '2.1rem', sm: '3rem' }, lineHeight: 1.08 }}
        >
          Shorten links with clarity and control.
        </Typography>
        <Typography variant='body1' color='text.secondary' className='mx-auto max-w-xl'>
          Create fast short URLs with instant scannable QR previews—or sign in for custom aliases,
          launch scheduling, click caps, and real-time analytics.
        </Typography>
      </Box>

      <Card className='mx-auto w-full max-w-3xl'>
        <CardContent className='p-5 sm:p-7'>
          <form onSubmit={e => void handleSubmit(e)} className='flex flex-col gap-4'>
            <Box className='flex flex-col gap-3 sm:flex-row'>
              <TextField
                fullWidth
                size='medium'
                label='Destination URL'
                placeholder='https://example.com/articles/release-notes'
                value={originalUrl}
                onChange={e => setOriginalUrl(e.target.value)}
                InputProps={{
                  startAdornment: (
                    <InputAdornment position='start'>
                      <Icon icon='tabler:world' width={20} />
                    </InputAdornment>
                  )
                }}
              />
              <Button
                type='submit'
                variant='contained'
                size='large'
                disabled={submitting}
                className='w-full sm:w-auto'
                sx={{ minWidth: { sm: 168 }, height: 48, flexShrink: 0 }}
                startIcon={<Icon icon='tabler:sparkles' width={19} />}
              >
                {submitting ? 'Shortening...' : 'Shorten URL'}
              </Button>
            </Box>

            <Box className='flex flex-wrap items-center justify-between gap-2'>
              <Box
                role='tablist'
                aria-label='Composer options'
                className='inline-flex max-w-full flex-wrap items-center gap-1 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-subtle)] p-1'
              >
                {COMPOSER_TABS.map(tab => {
                  const selected = composerTab === tab.id
                  return (
                    <Button
                      key={tab.id}
                      role='tab'
                      type='button'
                      size='small'
                      aria-selected={selected}
                      onClick={() => setComposerTab(tab.id)}
                      startIcon={<Icon icon={tab.icon} width={15} />}
                      sx={{
                        borderRadius: '8px',
                        px: 1.5,
                        py: 0.6,
                        bgcolor: selected ? 'background.paper' : 'transparent',
                        color: selected ? 'text.primary' : 'text.secondary',
                        boxShadow: selected ? '0 1px 2px rgba(0,0,0,0.06)' : 'none',
                        '&:hover': {
                          bgcolor: selected ? 'background.paper' : 'action.hover'
                        }
                      }}
                    >
                      {tab.label}
                    </Button>
                  )
                })}
              </Box>

              {destinationHost && (
                <Chip
                  size='small'
                  variant='outlined'
                  icon={<Icon icon='tabler:arrow-right' width={14} />}
                  label={`Host: ${destinationHost}`}
                  sx={{ fontFamily: 'monospace', fontSize: '0.72rem' }}
                />
              )}
            </Box>

            {composerTab === 'utm' && (
              <Box className='rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-4'>
                <Grid container spacing={2}>
                  <Grid item xs={12} sm={4}>
                    <TextField
                      fullWidth
                      label='utm_source'
                      placeholder='newsletter'
                      value={utmSource}
                      onChange={e => setUtmSource(e.target.value)}
                    />
                  </Grid>
                  <Grid item xs={12} sm={4}>
                    <TextField
                      fullWidth
                      label='utm_medium'
                      placeholder='email'
                      value={utmMedium}
                      onChange={e => setUtmMedium(e.target.value)}
                    />
                  </Grid>
                  <Grid item xs={12} sm={4}>
                    <TextField
                      fullWidth
                      label='utm_campaign'
                      placeholder='spring_launch'
                      value={utmCampaign}
                      onChange={e => setUtmCampaign(e.target.value)}
                    />
                  </Grid>
                </Grid>
              </Box>
            )}

            {composerTab === 'advanced' && (
              <Box className='rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-4'>
                {isAuthenticated ? (
                  <Grid container spacing={2}>
                    {customDomains && customDomains.length > 0 && (
                      <Grid item xs={12}>
                        <FormControl fullWidth size='small'>
                          <InputLabel id='public-domain-select-label'>Domain</InputLabel>
                          <Select
                            labelId='public-domain-select-label'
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
                      </Grid>
                    )}
                    <Grid item xs={12} sm={6}>
                      <TextField
                        fullWidth
                        label='Custom alias (optional)'
                        placeholder='summer-launch'
                        value={customAlias}
                        onChange={e => setCustomAlias(e.target.value)}
                        helperText='3-50 lowercase letters, numbers, or hyphens'
                      />
                    </Grid>
                    <Grid item xs={12} sm={6}>
                      <TextField
                        fullWidth
                        label='Title / Label (optional)'
                        placeholder='Q4 Campaign'
                        value={title}
                        onChange={e => setTitle(e.target.value)}
                      />
                    </Grid>
                    <Grid item xs={12} sm={4}>
                      <DateTimePickerField
                        label='Starts at (optional)'
                        value={activatesAt}
                        onChange={setActivatesAt}
                        disablePast
                      />
                    </Grid>
                    <Grid item xs={12} sm={4}>
                      <DateTimePickerField
                        label='Expires at (optional)'
                        value={expiresAt}
                        onChange={setExpiresAt}
                        disablePast
                      />
                    </Grid>
                    <Grid item xs={12} sm={4}>
                      <TextField
                        fullWidth
                        type='number'
                        label='Max clicks (optional)'
                        inputProps={{ min: 1 }}
                        value={isOneTime ? '1' : maxClicks}
                        disabled={isOneTime}
                        helperText={isOneTime ? 'Locked to 1 for burn links' : undefined}
                        onChange={e => setMaxClicks(e.target.value)}
                      />
                    </Grid>

                    <Grid item xs={12} sm={6}>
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
                              Auto-expires after 1 click (immune to bot previews)
                            </Typography>
                          </Box>
                        }
                      />
                    </Grid>

                    <Grid item xs={12} sm={6}>
                      <TextField
                        fullWidth
                        label='Passphrase (optional)'
                        placeholder='Secret to unlock link'
                        type={showPassword ? 'text' : 'password'}
                        value={password}
                        onChange={e => setPassword(e.target.value)}
                        helperText='4–128 characters'
                        InputProps={{
                          endAdornment: (
                            <InputAdornment position='end'>
                              <IconButton
                                size='small'
                                onClick={() => setShowPassword(prev => !prev)}
                                edge='end'
                              >
                                <Icon icon={showPassword ? 'tabler:eye-off' : 'tabler:eye'} width={18} />
                              </IconButton>
                            </InputAdornment>
                          )
                        }}
                      />
                    </Grid>

                    {/* Open Graph Overrides */}
                    <Grid item xs={12}>
                      <Box className='rounded-lg border border-[var(--border-hairline)] p-3'>
                        <Box className='mb-2 flex items-center justify-between'>
                          <Box className='flex items-center gap-1.5'>
                            <Icon icon='tabler:share' width={16} className='text-[var(--accent-text)]' />
                            <Typography variant='subtitle2' fontWeight={600}>
                              Social Preview Overrides (Open Graph)
                            </Typography>
                          </Box>
                          <Button
                            size='small'
                            variant='outlined'
                            disabled={fetchingMetadata || !originalUrl.trim()}
                            onClick={() => void handleFetchMetadata()}
                            startIcon={<Icon icon='tabler:world-download' width={14} />}
                          >
                            {fetchingMetadata ? 'Fetching...' : 'Fetch from URL'}
                          </Button>
                        </Box>
                        <Grid container spacing={2}>
                          <Grid item xs={12} sm={6}>
                            <TextField
                              fullWidth
                              size='small'
                              label='OG Title (optional)'
                              placeholder='Exclusive Announcement'
                              inputProps={{ maxLength: 120 }}
                              value={ogTitle}
                              onChange={e => setOgTitle(e.target.value)}
                            />
                          </Grid>
                          <Grid item xs={12} sm={6}>
                            <TextField
                              fullWidth
                              size='small'
                              label='OG Image URL (optional)'
                              placeholder='https://example.com/cover.png'
                              inputProps={{ maxLength: 2048 }}
                              value={ogImageUrl}
                              onChange={e => setOgImageUrl(e.target.value)}
                            />
                          </Grid>
                          <Grid item xs={12}>
                            <TextField
                              fullWidth
                              size='small'
                              multiline
                              rows={2}
                              label='OG Description (optional)'
                              placeholder='Click to read our full special release...'
                              inputProps={{ maxLength: 300 }}
                              value={ogDescription}
                              onChange={e => setOgDescription(e.target.value)}
                            />
                          </Grid>
                        </Grid>
                      </Box>
                    </Grid>
                  </Grid>
                ) : (
                  <Box className='flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center'>
                    <Box className='flex items-center gap-3'>
                      <Box
                        className='flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[var(--accent-soft-border)] bg-[var(--accent-soft-bg)] text-[var(--accent-text)]'
                      >
                        <Icon icon='tabler:sparkles' width={18} />
                      </Box>
                      <Typography variant='body2' color='text.secondary' sx={{ lineHeight: 1.5 }}>
                        Create a free account to unlock{' '}
                        <Box component='span' fontWeight={600} color='text.primary'>
                          custom aliases, launch scheduling, password protection, burn links, and custom social previews
                        </Box>
                        .
                      </Typography>
                    </Box>
                    <Box className='flex flex-wrap items-center gap-2 self-stretch sm:self-auto'>
                      <GoogleAuthButton
                        layout='inline'
                        size='medium'
                        nextPath='/'
                        testId='home-alias-google-oauth-button'
                      />
                      <Button
                        component={Link}
                        href='/register'
                        variant='contained'
                        color='primary'
                        size='medium'
                        endIcon={<Icon icon='tabler:arrow-right' width={16} />}
                        className='shrink-0 whitespace-nowrap flex-1 sm:flex-initial'
                        sx={{
                          borderRadius: 2.5,
                          px: 2.5,
                          fontWeight: 600,
                          boxShadow: 'none',
                          '&:hover': { boxShadow: 'none' }
                        }}
                      >
                        Create free account
                      </Button>
                    </Box>
                  </Box>
                )}
              </Box>
            )}

            {errorMsg && <Alert severity='error'>{errorMsg}</Alert>}
          </form>

          {result && (
            <Box className='mt-5 rounded-2xl border border-[var(--accent-soft-border)] bg-[var(--accent-soft-bg)] p-4'>
              <Box className='flex flex-col justify-between gap-4 sm:flex-row sm:items-center'>
                <Box className='min-w-0 flex-1'>
                  <Typography
                    variant='caption'
                    color='primary.main'
                    fontWeight={700}
                    sx={{ letterSpacing: '0.05em' }}
                  >
                    SHORTENED LINK READY
                  </Typography>
                  {isSafeHttpUrl(result.short_url) ? (
                    <Typography variant='h6' className='mt-0.5 break-all font-mono sm:truncate'>
                      <a
                        href={result.short_url}
                        target='_blank'
                        rel='noopener noreferrer'
                        className='text-[var(--accent-text)] no-underline hover:underline'
                      >
                        {result.short_url}
                      </a>
                    </Typography>
                  ) : (
                    <Typography variant='h6'>{result.short_code}</Typography>
                  )}
                  <Typography variant='caption' color='text.secondary' display='block'>
                    Redirects to {truncateDisplayUrl(result.original_url, 64)}
                  </Typography>

                  <Box className='mt-2 flex flex-wrap gap-1.5'>
                    {result.has_password && (
                      <Chip
                        size='small'
                        icon={<Icon icon='tabler:lock' width={13} />}
                        label='Password Protected'
                        color='warning'
                        variant='outlined'
                        sx={{ height: 20, fontSize: '0.68rem' }}
                      />
                    )}
                    {result.is_one_time && (
                      <Chip
                        size='small'
                        icon={<Icon icon='tabler:flame' width={13} />}
                        label='One-Time Burn'
                        color='error'
                        variant='outlined'
                        sx={{ height: 20, fontSize: '0.68rem' }}
                      />
                    )}
                    {(result.og_title || result.og_image_url) && (
                      <Chip
                        size='small'
                        icon={<Icon icon='tabler:share' width={13} />}
                        label='Social OG Card'
                        color='info'
                        variant='outlined'
                        sx={{ height: 20, fontSize: '0.68rem' }}
                      />
                    )}
                  </Box>

                  <Box className='mt-3 flex flex-wrap items-center gap-2'>
                    <Button
                      variant='contained'
                      size='small'
                      onClick={() => void handleCopy(result.short_url, 'result')}
                      startIcon={
                        <Icon
                          icon={copiedKey === 'result' ? 'tabler:check' : 'tabler:copy'}
                          width={16}
                        />
                      }
                    >
                      {copiedKey === 'result' ? 'Copied' : 'Copy Link'}
                    </Button>
                    <Button
                      variant='outlined'
                      size='small'
                      onClick={() =>
                        setQrTarget({
                          shortCode: result.short_code,
                          shortUrl: result.short_url,
                          id: result.id
                        })
                      }
                      startIcon={<Icon icon='tabler:qrcode' width={16} />}
                    >
                      Customize QR
                    </Button>
                    {isAuthenticated && result.id && (
                      <Button
                        component={Link}
                        href={`/dashboard/links/${result.id}`}
                        variant='outlined'
                        color='secondary'
                        size='small'
                        startIcon={<Icon icon='tabler:chart-bar' width={16} />}
                      >
                        Analytics
                      </Button>
                    )}
                  </Box>
                </Box>

                {isSafeHttpUrl(result.short_url) && (
                  <Box className='flex flex-col items-center self-center rounded-xl border border-[var(--border-hairline)] bg-white p-2'>
                    <canvas
                      ref={inlineQrRef}
                      aria-label={`Inline QR code for ${result.short_code}`}
                      data-testid='inline-qr-canvas'
                      className='block h-[112px] w-[112px]'
                    />
                  </Box>
                )}
              </Box>
            </Box>
          )}
        </CardContent>
      </Card>

      {recentLinks.length > 0 && (
        <Card className='mx-auto w-full max-w-3xl'>
          <CardContent className='p-5'>
            <Box className='mb-4 flex flex-wrap items-center justify-between gap-2'>
              <Box>
                <Typography variant='subtitle1' fontWeight={700}>
                  Recent Links on This Browser
                </Typography>
                <Typography variant='caption' color='text.secondary'>
                  {isAuthenticated
                    ? 'Claim these guest links to manage and track them in your dashboard.'
                    : 'Sign in or register to claim these links into your permanent dashboard.'}
                </Typography>
              </Box>
              {isAuthenticated && claimableLinks.length > 0 ? (
                <Button
                  size='small'
                  variant='contained'
                  disabled={claiming}
                  onClick={() => void handleClaimRecent()}
                  startIcon={<Icon icon='tabler:link-plus' width={16} />}
                >
                  {claiming ? 'Claiming...' : `Claim ${claimableLinks.length} Link(s)`}
                </Button>
              ) : (
                !isAuthenticated && (
                  <GoogleAuthButton
                    layout='inline'
                    size='small'
                    nextPath='/dashboard'
                    testId='home-claim-google-oauth-button'
                  />
                )
              )}
            </Box>

            <Box className='grid grid-cols-1 gap-3 md:grid-cols-2'>
              {recentLinks.map(item => {
                const copyId = `recent-${item.short_code}`
                const isCopied = copiedKey === copyId
                return (
                  <Box
                    key={item.short_code}
                    className='flex min-w-0 flex-col justify-between gap-3 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3.5'
                  >
                    <Box className='min-w-0'>
                      <Box className='flex items-center justify-between gap-2'>
                        {isSafeHttpUrl(item.short_url) ? (
                          <a
                            href={item.short_url}
                            target='_blank'
                            rel='noopener noreferrer'
                            className='truncate font-mono text-sm font-semibold text-[var(--accent-text)] no-underline hover:underline'
                          >
                            /{item.short_code}
                          </a>
                        ) : (
                          <span className='font-mono text-sm font-semibold'>/{item.short_code}</span>
                        )}
                        <Tooltip title={formatDateTime(item.created_at)} arrow>
                          <Typography variant='caption' color='text.secondary' className='tabular-nums'>
                            {formatRelativeTime(item.created_at)}
                          </Typography>
                        </Tooltip>
                      </Box>
                      <Typography variant='caption' color='text.secondary' display='block' noWrap>
                        {truncateDisplayUrl(item.original_url, 48)}
                      </Typography>
                    </Box>

                    <Box className='flex items-center justify-end gap-1.5'>
                      <Button
                        size='small'
                        variant='outlined'
                        onClick={() => void handleCopy(item.short_url, copyId)}
                        startIcon={
                          <Icon icon={isCopied ? 'tabler:check' : 'tabler:copy'} width={14} />
                        }
                      >
                        {isCopied ? 'Copied' : 'Copy'}
                      </Button>
                      <Button
                        size='small'
                        variant='text'
                        onClick={() =>
                          setQrTarget({
                            shortCode: item.short_code,
                            shortUrl: item.short_url
                          })
                        }
                        startIcon={<Icon icon='tabler:qrcode' width={14} />}
                      >
                        QR
                      </Button>
                    </Box>
                  </Box>
                )
              })}
            </Box>
          </CardContent>
        </Card>
      )}

      <Grid container spacing={3}>
        <Grid item xs={12} md={4}>
          <Card className='h-full'>
            <CardContent className='flex flex-col gap-2.5 p-5'>
              <Box className='flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--badge-indigo-bg)] text-[var(--badge-indigo-fg)]'>
                <Icon icon='tabler:bolt' width={22} />
              </Box>
              <Typography variant='subtitle1' fontWeight={700}>
                Redis-Cached Redirects
              </Typography>
              <Typography variant='body2' color='text.secondary'>
                Temporary 302 redirects resolve from Redis with negative 404 caching while
                stream-batching telemetry cleanly.
              </Typography>
            </CardContent>
          </Card>
        </Grid>
        <Grid item xs={12} md={4}>
          <Card className='h-full'>
            <CardContent className='flex flex-col gap-2.5 p-5'>
              <Box className='flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--badge-sky-bg)] text-[var(--badge-sky-fg)]'>
                <Icon icon='tabler:lock-check' width={22} />
              </Box>
              <Typography variant='subtitle1' fontWeight={700}>
                SSRF & Abuse Defense
              </Typography>
              <Typography variant='body2' color='text.secondary'>
                Validates DNS against private ranges and domain blocklists, enforces HIBP password
                checks, and secures sessions in HttpOnly cookies.
              </Typography>
            </CardContent>
          </Card>
        </Grid>
        <Grid item xs={12} md={4}>
          <Card className='h-full'>
            <CardContent className='flex flex-col gap-2.5 p-5'>
              <Box className='flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--badge-emerald-bg)] text-[var(--badge-emerald-fg)]'>
                <Icon icon='tabler:chart-dots' width={22} />
              </Box>
              <Typography variant='subtitle1' fontWeight={700}>
                Privacy-First Insights
              </Typography>
              <Typography variant='body2' color='text.secondary'>
                Tracks unique visitors with HMAC-SHA256 IP digests, country breakdowns, referrer
                domains, and CSV exports.
              </Typography>
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      <Box className='text-center'>
        <Typography variant='caption' color='text.secondary'>
          Spot a suspicious short link?{' '}
          <Link
            href='/report'
            className='font-semibold text-[var(--text-ink)] no-underline hover:underline'
          >
            Report abuse
          </Link>
        </Typography>
      </Box>

      {qrTarget && (
        <QrCodeModal
          open={Boolean(qrTarget)}
          onClose={() => setQrTarget(null)}
          shortCode={qrTarget.shortCode}
          shortUrl={qrTarget.shortUrl}
          linkId={qrTarget.id}
        />
      )}
    </Box>
  )

  if (isAuthenticated) {
    return <VerticalLayout>{mainBody}</VerticalLayout>
  }

  return (
    <Box
      className='flex min-h-screen flex-col'
      sx={{ bgcolor: 'background.default', color: 'text.primary' }}
    >
      <Navbar showBrand />
      <Box component='main' className='flex flex-1 flex-col'>
        {mainBody}
      </Box>
      <Footer />
    </Box>
  )
}
