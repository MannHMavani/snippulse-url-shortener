'use client'

import { useEffect, useRef, useState } from 'react'

import { Icon } from '@iconify/react/offline'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogTitle from '@mui/material/DialogTitle'
import FormControl from '@mui/material/FormControl'
import InputLabel from '@mui/material/InputLabel'
import MenuItem from '@mui/material/MenuItem'
import Select from '@mui/material/Select'
import Typography from '@mui/material/Typography'
import QRCode from 'qrcode'

import { isSafeHttpUrl } from '@/utils/urlUtils'
import { useToast } from '@core/hooks/useToast'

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

export default function QrCodeModal({
  open,
  onClose,
  shortCode,
  shortUrl,
  linkId
}: QrCodeModalProps) {
  const { showToast } = useToast()
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const [renderFailed, setRenderFailed] = useState(false)
  const [presetIdx, setPresetIdx] = useState(0)
  const [boxSize, setBoxSize] = useState(10)
  const [ecc, setEcc] = useState<'L' | 'M' | 'Q' | 'H'>('M')

  const activePreset = COLOR_PRESETS[presetIdx]

  useEffect(() => {
    if (!open || !isSafeHttpUrl(shortUrl)) return
    setRenderFailed(false)
    const timer = setTimeout(() => {
      if (!canvasRef.current) return
      QRCode.toCanvas(canvasRef.current, shortUrl, {
        width: 220,
        margin: 2,
        errorCorrectionLevel: ecc,
        color: { dark: activePreset.fg, light: activePreset.bg }
      }).catch(() => {
        setRenderFailed(true)
      })
    }, 30)
    return () => clearTimeout(timer)
  }, [open, shortUrl, activePreset.fg, activePreset.bg, ecc])

  const getDownloadHref = (format: 'png' | 'svg') => {
    const query = new URLSearchParams({
      format,
      size: String(boxSize),
      fg: activePreset.fg,
      bg: activePreset.bg,
      ecc
    })
    if (linkId && linkId > 0) {
      return `/api/v1/links/${linkId}/qr?${query.toString()}`
    }
    return `/api/v1/links/qr/${encodeURIComponent(shortCode)}?${query.toString()}`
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

  return (
    <Dialog open={open} onClose={onClose} maxWidth='xs' fullWidth>
      <DialogTitle className='flex items-center justify-between'>
        <span>QR Studio</span>
        <Typography variant='caption' color='text.secondary' className='font-mono'>
          /{shortCode}
        </Typography>
      </DialogTitle>
      <DialogContent className='flex flex-col items-center gap-4 pt-2'>
        <Box
          className='flex h-[244px] w-[244px] items-center justify-center rounded-2xl p-3'
          sx={{ border: '1px solid', borderColor: 'divider', bgcolor: activePreset.bg }}
        >
          {renderFailed ? (
            <Typography variant='body2' color='error'>
              Unable to generate QR preview.
            </Typography>
          ) : (
            <canvas ref={canvasRef} aria-label={`QR code for ${shortCode}`} />
          )}
        </Box>

        <Box className='flex w-full items-center justify-center gap-2'>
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

        <Box className='grid w-full grid-cols-2 gap-2'>
          <FormControl size='small' fullWidth>
            <InputLabel id='qr-size-label'>Export Size</InputLabel>
            <Select
              labelId='qr-size-label'
              label='Export Size'
              value={boxSize}
              onChange={e => setBoxSize(Number(e.target.value))}
            >
              <MenuItem value={6}>Small</MenuItem>
              <MenuItem value={10}>Medium</MenuItem>
              <MenuItem value={16}>Large</MenuItem>
            </Select>
          </FormControl>

          <FormControl size='small' fullWidth>
            <InputLabel id='qr-ecc-label'>Correction</InputLabel>
            <Select
              labelId='qr-ecc-label'
              label='Correction'
              value={ecc}
              onChange={e => setEcc(e.target.value as 'L' | 'M' | 'Q' | 'H')}
            >
              <MenuItem value='L'>Low (7%)</MenuItem>
              <MenuItem value='M'>Medium (15%)</MenuItem>
              <MenuItem value='Q'>Quartile (25%)</MenuItem>
              <MenuItem value='H'>High (30%)</MenuItem>
            </Select>
          </FormControl>
        </Box>

        {isSafeHttpUrl(shortUrl) && (
          <Typography
            variant='body2'
            color='text.secondary'
            className='max-w-full break-all text-center font-mono text-xs'
          >
            {shortUrl}
          </Typography>
        )}

        <Box className='flex w-full gap-2'>
          <Button
            component='a'
            href={getDownloadHref('png')}
            download={`qr-${shortCode}.png`}
            variant='contained'
            fullWidth
            startIcon={<Icon icon='tabler:download' width={18} />}
          >
            PNG
          </Button>
          <Button
            component='a'
            href={getDownloadHref('svg')}
            download={`qr-${shortCode}.svg`}
            variant='outlined'
            fullWidth
            startIcon={<Icon icon='tabler:vector-bezier-2' width={18} />}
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
