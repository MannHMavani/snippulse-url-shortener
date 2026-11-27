'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import type { ChangeEvent } from 'react'

import { Icon } from '@iconify/react/offline'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Chip from '@mui/material/Chip'
import CircularProgress from '@mui/material/CircularProgress'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogTitle from '@mui/material/DialogTitle'
import FormControl from '@mui/material/FormControl'
import IconButton from '@mui/material/IconButton'
import InputLabel from '@mui/material/InputLabel'
import MenuItem from '@mui/material/MenuItem'
import Select from '@mui/material/Select'
import Tooltip from '@mui/material/Tooltip'
import Typography from '@mui/material/Typography'
import { useTheme } from '@mui/material/styles'
import useMediaQuery from '@mui/material/useMediaQuery'
import QRCode from 'qrcode'

import {
  downloadCustomQrAction,
  downloadOwnedCustomQrAction
} from '@/api-actions/linkActions'
import { isSafeHttpUrl } from '@/utils/urlUtils'
import { useToast } from '@core/hooks/useToast'
import type { QrPresetLogo } from '@menu/components/links/types/linkTypes'

interface QrCodeModalProps {
  open: boolean
  onClose: () => void
  shortCode: string
  shortUrl: string
  linkId?: number | null
}

const COLOR_PRESETS = [
  { label: 'Slate', fg: '#0F172A', bg: '#FFFFFF' },
  { label: 'Indigo', fg: '#4F46E5', bg: '#FFFFFF' },
  { label: 'Emerald', fg: '#047857', bg: '#ECFDF5' },
  { label: 'Midnight', fg: '#FFFFFF', bg: '#0F172A' }
] as const

const LOGO_PRESETS: Array<{ id: QrPresetLogo; label: string; icon: string }> = [
  { id: 'none', label: 'None', icon: 'tabler:ban' },
  { id: 'snippulse', label: 'Pulse', icon: 'tabler:activity' },
  { id: 'sparkles', label: 'Sparkle', icon: 'tabler:sparkles' },
  { id: 'shopping_bag', label: 'Shop', icon: 'tabler:shopping-bag' },
  { id: 'shield', label: 'Shield', icon: 'tabler:shield-check' }
]

export default function QrCodeModal({
  open,
  onClose,
  shortCode,
  shortUrl,
  linkId
}: QrCodeModalProps) {
  const { showToast } = useToast()
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  const [renderFailed, setRenderFailed] = useState(false)
  const [presetIdx, setPresetIdx] = useState(0)
  const [boxSize, setBoxSize] = useState(10)
  const [ecc, setEcc] = useState<'L' | 'M' | 'Q' | 'H'>('M')
  const [presetLogo, setPresetLogo] = useState<QrPresetLogo>('none')
  const [customLogoFile, setCustomLogoFile] = useState<File | null>(null)
  const [customLogoPreview, setCustomLogoPreview] = useState<string | null>(null)
  const [downloadingFormat, setDownloadingFormat] = useState<'png' | 'svg' | null>(null)

  const activePreset = COLOR_PRESETS[presetIdx]

  // QR Scan Attribution: Append ?s=qr so scans are marked source="qr"
  const qrEncodedUrl = useMemo(() => {
    if (!shortUrl) return ''
    try {
      const u = new URL(shortUrl)
      u.searchParams.set('s', 'qr')
      return u.toString()
    } catch {
      return shortUrl.includes('?') ? `${shortUrl}&s=qr` : `${shortUrl}?s=qr`
    }
  }, [shortUrl])

  const hasLogo = presetLogo !== 'none' || Boolean(customLogoFile)
  const effectiveEcc = hasLogo ? 'H' : ecc

  // Cleanup object preview URL
  useEffect(() => {
    if (!customLogoFile) {
      setCustomLogoPreview(null)
      return
    }
    const url = URL.createObjectURL(customLogoFile)
    setCustomLogoPreview(url)
    return () => {
      URL.revokeObjectURL(url)
    }
  }, [customLogoFile])

  // Canvas Drawing with Center Logo Overlay
  useEffect(() => {
    if (!open || !isSafeHttpUrl(qrEncodedUrl)) return
    setRenderFailed(false)

    const timer = setTimeout(() => {
      const canvas = canvasRef.current
      if (!canvas) return

      QRCode.toCanvas(canvas, qrEncodedUrl, {
        width: 240,
        margin: 2,
        errorCorrectionLevel: effectiveEcc,
        color: { dark: activePreset.fg, light: activePreset.bg }
      })
        .then(() => {
          if (!hasLogo) return

          const ctx = canvas.getContext('2d')
          if (!ctx) return

          const cw = canvas.width
          const ch = canvas.height
          const cx = cw / 2
          const cy = ch / 2
          const badgeSize = cw * 0.26
          const innerSize = cw * 0.18
          const badgeRadius = 8

          // Draw center white badge with subtle border
          ctx.save()
          ctx.fillStyle = '#FFFFFF'
          ctx.strokeStyle = activePreset.fg
          ctx.lineWidth = 1.5

          ctx.beginPath()
          ctx.roundRect(
            cx - badgeSize / 2,
            cy - badgeSize / 2,
            badgeSize,
            badgeSize,
            badgeRadius
          )
          ctx.fill()
          ctx.stroke()

          if (customLogoPreview) {
            const img = new Image()
            img.onload = () => {
              ctx.drawImage(
                img,
                cx - innerSize / 2,
                cy - innerSize / 2,
                innerSize,
                innerSize
              )
              ctx.restore()
            }
            img.src = customLogoPreview
          } else {
            // Draw Preset Icon
            ctx.fillStyle = activePreset.fg
            ctx.strokeStyle = activePreset.fg
            ctx.lineWidth = 2.5
            ctx.lineCap = 'round'
            ctx.lineJoin = 'round'

            if (presetLogo === 'snippulse') {
              // ECG pulse line
              ctx.beginPath()
              ctx.moveTo(cx - 14, cy)
              ctx.lineTo(cx - 7, cy)
              ctx.lineTo(cx - 3, cy - 10)
              ctx.lineTo(cx + 3, cy + 10)
              ctx.lineTo(cx + 7, cy)
              ctx.lineTo(cx + 14, cy)
              ctx.stroke()
            } else if (presetLogo === 'sparkles') {
              // Star sparkle
              ctx.beginPath()
              ctx.moveTo(cx, cy - 12)
              ctx.lineTo(cx + 3, cy - 3)
              ctx.lineTo(cx + 12, cy)
              ctx.lineTo(cx + 3, cy + 3)
              ctx.lineTo(cx, cy + 12)
              ctx.lineTo(cx - 3, cy + 3)
              ctx.lineTo(cx - 12, cy)
              ctx.lineTo(cx - 3, cy - 3)
              ctx.closePath()
              ctx.fill()
            } else if (presetLogo === 'shopping_bag') {
              // Bag
              ctx.beginPath()
              ctx.strokeRect(cx - 10, cy - 6, 20, 16)
              ctx.beginPath()
              ctx.arc(cx, cy - 6, 6, Math.PI, 0)
              ctx.stroke()
            } else if (presetLogo === 'shield') {
              // Shield
              ctx.beginPath()
              ctx.moveTo(cx, cy - 11)
              ctx.lineTo(cx + 10, cy - 6)
              ctx.lineTo(cx + 10, cy + 2)
              ctx.bezierCurveTo(cx + 10, cy + 8, cx, cy + 12, cx, cy + 12)
              ctx.bezierCurveTo(cx, cy + 12, cx - 10, cy + 8, cx - 10, cy + 2)
              ctx.lineTo(cx - 10, cy - 6)
              ctx.closePath()
              ctx.fill()
            }
            ctx.restore()
          }
        })
        .catch(() => {
          setRenderFailed(true)
        })
    }, 40)

    return () => clearTimeout(timer)
  }, [
    open,
    qrEncodedUrl,
    activePreset.fg,
    activePreset.bg,
    effectiveEcc,
    hasLogo,
    presetLogo,
    customLogoPreview
  ])

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return

    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
      showToast('Logo must be a PNG, JPEG, or WebP image.', 'error')
      return
    }
    if (file.size > 512 * 1024) {
      showToast('Logo file size must be 512KB or smaller.', 'error')
      return
    }

    setPresetLogo('none')
    setCustomLogoFile(file)
    showToast('Custom logo applied. Error correction auto-upgraded to High.', 'info')
  }

  const handleClearCustomLogo = () => {
    setCustomLogoFile(null)
    if (fileInputRef.current) {
      fileInputRef.current.value = ''
    }
  }

  const handleDownload = async (format: 'png' | 'svg') => {
    setDownloadingFormat(format)
    try {
      const formData = new FormData()
      formData.append('format', format)
      formData.append('size', String(boxSize))
      formData.append('fg', activePreset.fg)
      formData.append('bg', activePreset.bg)
      formData.append('ecc', effectiveEcc)
      formData.append('preset_logo', presetLogo)

      if (customLogoFile) {
        formData.append('logo_file', customLogoFile)
      }

      let blob: Blob
      if (linkId && linkId > 0) {
        blob = await downloadOwnedCustomQrAction(linkId, formData)
      } else {
        blob = await downloadCustomQrAction(shortCode, formData)
      }

      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `qr-${shortCode}.${format}`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)

      showToast(`QR code downloaded as ${format.toUpperCase()}.`, 'success')
    } catch {
      showToast('Failed to download custom QR code.', 'error')
    } finally {
      setDownloadingFormat(null)
    }
  }

  const handleCopyImage = async () => {
    const canvas = canvasRef.current
    if (!canvas || typeof ClipboardItem === 'undefined') {
      showToast('Image clipboard copy is not supported in this browser.', 'warning')
      return
    }
    try {
      const blob = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, 'image/png'))
      if (!blob) throw new Error('Empty canvas')
      await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })])
      showToast('QR image copied to clipboard.', 'success')
    } catch {
      showToast('Unable to copy QR image automatically.', 'warning')
    }
  }

  const theme = useTheme()
  const isMobile = useMediaQuery(theme.breakpoints.down('sm'))

  return (
    <Dialog open={open} onClose={onClose} maxWidth='xs' fullWidth fullScreen={isMobile}>
      <DialogTitle className='flex items-center justify-between gap-2' sx={{ borderBottom: '1px solid', borderColor: 'divider' }}>
        <span>QR Studio</span>
        <Typography variant='caption' color='text.secondary' className='truncate font-mono'>
          /{shortCode}
        </Typography>
      </DialogTitle>
      <DialogContent className='flex flex-col items-center gap-4 pt-4'>
        <Box
          className='flex aspect-square w-full max-w-[260px] items-center justify-center rounded-2xl p-3'
          sx={{ border: '1px solid', borderColor: 'divider', bgcolor: activePreset.bg }}
        >
          {renderFailed ? (
            <Typography variant='body2' color='error'>
              Unable to generate QR preview.
            </Typography>
          ) : (
            <canvas ref={canvasRef} className='max-h-full max-w-full' aria-label={`QR code for ${shortCode}`} />
          )}
        </Box>

        {/* Color Presets */}
        <Box className='flex w-full flex-wrap items-center justify-center gap-2'>
          {COLOR_PRESETS.map((preset, idx) => (
            <Button
              key={preset.label}
              size='small'
              variant={idx === presetIdx ? 'contained' : 'outlined'}
              onClick={() => setPresetIdx(idx)}
              sx={{ minWidth: 0, px: 1.5 }}
            >
              {preset.label}
            </Button>
          ))}
        </Box>

        {/* Center Logo Controls */}
        <Box className='w-full rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3'>
          <Box className='mb-2 flex items-center justify-between'>
            <Typography variant='caption' fontWeight={700} color='text.secondary'>
              CENTER LOGO OVERLAY
            </Typography>
            {hasLogo && (
              <Chip
                label='ECC: High (30%)'
                size='small'
                color='primary'
                sx={{ height: 18, fontSize: '0.65rem' }}
              />
            )}
          </Box>

          {/* Preset Badges */}
          <Box className='flex flex-wrap gap-1.5'>
            {LOGO_PRESETS.map(preset => (
              <Button
                key={preset.id}
                size='small'
                variant={presetLogo === preset.id && !customLogoFile ? 'contained' : 'outlined'}
                onClick={() => {
                  handleClearCustomLogo()
                  setPresetLogo(preset.id)
                }}
                startIcon={<Icon icon={preset.icon} width={15} />}
                sx={{ px: 1.5, py: 0.5, fontSize: '0.75rem', minWidth: 0 }}
              >
                {preset.label}
              </Button>
            ))}
          </Box>

          {/* Custom Upload */}
          <Box className='mt-2.5 flex items-center justify-between gap-2'>
            <input
              type='file'
              ref={fileInputRef}
              accept='image/png,image/jpeg,image/webp'
              style={{ display: 'none' }}
              onChange={handleFileChange}
            />
            {customLogoFile ? (
              <Box className='flex flex-1 items-center justify-between rounded-lg border border-[var(--border-hairline)] px-2 py-1'>
                <Typography variant='caption' noWrap sx={{ maxWidth: 140 }}>
                  {customLogoFile.name}
                </Typography>
                <Tooltip title='Remove logo'>
                  <IconButton size='small' onClick={handleClearCustomLogo}>
                    <Icon icon='tabler:x' width={14} />
                  </IconButton>
                </Tooltip>
              </Box>
            ) : (
              <Button
                size='small'
                variant='outlined'
                onClick={() => fileInputRef.current?.click()}
                startIcon={<Icon icon='tabler:upload' width={14} />}
                sx={{ fontSize: '0.75rem' }}
              >
                Upload Brand Logo (PNG/JPG &le; 512KB)
              </Button>
            )}
          </Box>
        </Box>

        {/* Size & ECC Settings */}
        <Box className='grid w-full grid-cols-2 gap-2'>
          <FormControl size='small' fullWidth>
            <InputLabel id='qr-size-label'>Export Size</InputLabel>
            <Select
              labelId='qr-size-label'
              label='Export Size'
              value={boxSize}
              onChange={e => setBoxSize(Number(e.target.value))}
            >
              <MenuItem value={6}>Small (6x)</MenuItem>
              <MenuItem value={10}>Medium (10x)</MenuItem>
              <MenuItem value={16}>Large (16x)</MenuItem>
            </Select>
          </FormControl>

          <FormControl size='small' fullWidth>
            <InputLabel id='qr-ecc-label'>Correction</InputLabel>
            <Select
              labelId='qr-ecc-label'
              label='Correction'
              value={effectiveEcc}
              disabled={hasLogo}
              onChange={e => setEcc(e.target.value as 'L' | 'M' | 'Q' | 'H')}
            >
              <MenuItem value='L'>Low (7%)</MenuItem>
              <MenuItem value='M'>Medium (15%)</MenuItem>
              <MenuItem value='Q'>Quartile (25%)</MenuItem>
              <MenuItem value='H'>High (30% - Logo Safe)</MenuItem>
            </Select>
          </FormControl>
        </Box>

        {isSafeHttpUrl(shortUrl) && (
          <Box className='flex flex-col items-center gap-1 text-center'>
            <Typography
              variant='body2'
              color='text.secondary'
              className='max-w-full break-all font-mono text-xs'
            >
              {shortUrl}
            </Typography>
            <Typography variant='caption' color='text.disabled' sx={{ fontSize: '0.68rem' }}>
              Includes <span className='font-mono text-indigo-400'>?s=qr</span> scan attribution marker
            </Typography>
          </Box>
        )}

        <Box className='flex w-full gap-2'>
          <Button
            variant='contained'
            fullWidth
            disabled={downloadingFormat !== null}
            onClick={() => void handleDownload('png')}
            startIcon={
              downloadingFormat === 'png' ? (
                <CircularProgress size={16} color='inherit' />
              ) : (
                <Icon icon='tabler:download' width={18} />
              )
            }
          >
            PNG
          </Button>
          <Button
            variant='outlined'
            fullWidth
            disabled={downloadingFormat !== null}
            onClick={() => void handleDownload('svg')}
            startIcon={
              downloadingFormat === 'svg' ? (
                <CircularProgress size={16} color='inherit' />
              ) : (
                <Icon icon='tabler:vector-bezier-2' width={18} />
              )
            }
          >
            SVG
          </Button>
          <Button
            variant='outlined'
            color='secondary'
            onClick={() => void handleCopyImage()}
            aria-label='Copy QR image'
            sx={{ minWidth: 44 }}
          >
            <Icon icon='tabler:copy' width={18} />
          </Button>
        </Box>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} color='inherit'>
          Close
        </Button>
      </DialogActions>
    </Dialog>
  )
}
