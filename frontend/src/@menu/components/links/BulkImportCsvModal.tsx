'use client'

import { useRef, useState } from 'react'
import type { ChangeEvent } from 'react'

import { Icon } from '@iconify/react/offline'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Chip from '@mui/material/Chip'
import CircularProgress from '@mui/material/CircularProgress'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogTitle from '@mui/material/DialogTitle'
import Table from '@mui/material/Table'
import TableBody from '@mui/material/TableBody'
import TableCell from '@mui/material/TableCell'
import TableContainer from '@mui/material/TableContainer'
import TableHead from '@mui/material/TableHead'
import TableRow from '@mui/material/TableRow'
import Typography from '@mui/material/Typography'
import { useTheme } from '@mui/material/styles'
import useMediaQuery from '@mui/material/useMediaQuery'
import { useQueryClient } from '@tanstack/react-query'

import { extractApiErrorMessage } from '@/api/api'
import { downloadBulkQrZipAction, importLinksCsvAction } from '@/api-actions/linkActions'
import { useToast } from '@core/hooks/useToast'
import type { BulkCsvImportResult } from '@menu/components/links/types/linkTypes'

interface BulkImportCsvModalProps {
  open: boolean
  onClose: () => void
}

const SAMPLE_CSV =
  'original_url,custom_alias,title,tags,max_clicks\n' +
  'https://example.com/spring-sale,spring-sale,Spring Sale,promo;email,500\n' +
  'https://example.com/product-tour,,Product Tour,onboarding,\n'

export default function BulkImportCsvModal({ open, onClose }: BulkImportCsvModalProps) {
  const { showToast } = useToast()
  const queryClient = useQueryClient()
  const inputRef = useRef<HTMLInputElement | null>(null)

  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [uploading, setUploading] = useState(false)
  const [downloadingZip, setDownloadingZip] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [result, setResult] = useState<BulkCsvImportResult | null>(null)

  const handleClose = () => {
    if (uploading || downloadingZip) return
    setSelectedFile(null)
    setErrorMsg(null)
    setResult(null)
    onClose()
  }

  const handleDownloadSample = () => {
    const blob = new Blob([SAMPLE_CSV], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'snippulse-import-template.csv'
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]
    if (!f) return
    setErrorMsg(null)
    setResult(null)
    setSelectedFile(f)
  }

  const handleUpload = async () => {
    if (!selectedFile) return
    setUploading(true)
    setErrorMsg(null)
    try {
      const res = await importLinksCsvAction(selectedFile)
      setResult(res)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['links'] }),
        queryClient.invalidateQueries({ queryKey: ['link-tags'] }),
        queryClient.invalidateQueries({ queryKey: ['campaigns'] })
      ])
      showToast(`Imported ${res.created_count} link(s).`, 'success')
    } catch (err) {
      setErrorMsg(extractApiErrorMessage(err, 'Failed to import CSV file.'))
    } finally {
      setUploading(false)
    }
  }

  const handleDownloadCreatedQrs = async () => {
    if (!result || result.created_links.length === 0) return
    setDownloadingZip(true)
    try {
      const linkIds = result.created_links.map(l => l.id).filter(Boolean)
      const blob = await downloadBulkQrZipAction({
        link_ids: linkIds.slice(0, 100),
        format: 'png',
        size: 10,
        preset_logo: 'snippulse'
      })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'snippulse-imported-qrcodes.zip'
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
      showToast('QR ZIP archive downloaded.', 'success')
    } catch (err) {
      showToast(extractApiErrorMessage(err, 'Failed to export QR ZIP.'), 'error')
    } finally {
      setDownloadingZip(false)
    }
  }

  const theme = useTheme()
  const isMobile = useMediaQuery(theme.breakpoints.down('sm'))

  return (
    <Dialog open={open} onClose={handleClose} maxWidth='sm' fullWidth fullScreen={isMobile}>
      <DialogTitle className='flex flex-wrap items-center justify-between gap-2' sx={{ borderBottom: '1px solid', borderColor: 'divider' }}>
        <span>Bulk Import Links (CSV)</span>
        <Button
          size='small'
          variant='text'
          onClick={handleDownloadSample}
          startIcon={<Icon icon='tabler:file-download' width={16} />}
        >
          Sample CSV
        </Button>
      </DialogTitle>
      <DialogContent className='flex flex-col gap-4 pt-2'>
        <Typography variant='body2' color='text.secondary'>
          Upload a UTF-8 CSV (up to <strong>250 rows</strong> / 1 MB) with{' '}
          <code className='font-mono text-xs'>original_url</code> and optional{' '}
          <code className='font-mono text-xs'>custom_alias</code>,{' '}
          <code className='font-mono text-xs'>title</code>,{' '}
          <code className='font-mono text-xs'>tags</code> (semicolon-separated), and{' '}
          <code className='font-mono text-xs'>max_clicks</code>.
        </Typography>

        <Box className='flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-6 text-center'>
          <input
            ref={inputRef}
            type='file'
            accept='.csv,text/csv'
            style={{ display: 'none' }}
            onChange={handleFileChange}
          />
          <Icon icon='tabler:file-spreadsheet' width={32} className='text-[var(--accent-text)]' />
          <Typography variant='body2' fontWeight={600}>
            {selectedFile ? selectedFile.name : 'Choose a CSV file to import'}
          </Typography>
          <Button
            size='small'
            variant='outlined'
            disabled={uploading}
            onClick={() => inputRef.current?.click()}
          >
            {selectedFile ? 'Change File' : 'Select CSV File'}
          </Button>
        </Box>

        {errorMsg && <Alert severity='error'>{errorMsg}</Alert>}

        {result && (
          <Box className='flex flex-col gap-3'>
            <Box className='flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border-hairline)] p-3'>
              <Box className='flex items-center gap-2'>
                <Chip label={`${result.created_count} Created`} color='success' size='small' />
                {result.failed_count > 0 && (
                  <Chip label={`${result.failed_count} Failed`} color='error' size='small' />
                )}
              </Box>
              {result.created_links.length > 0 && (
                <Button
                  size='small'
                  variant='contained'
                  color='secondary'
                  disabled={downloadingZip}
                  onClick={() => void handleDownloadCreatedQrs()}
                  startIcon={
                    downloadingZip ? (
                      <CircularProgress size={14} color='inherit' />
                    ) : (
                      <Icon icon='tabler:file-zip' width={16} />
                    )
                  }
                >
                  Download QRs (.zip)
                </Button>
              )}
            </Box>

            {result.errors.length > 0 && (
              <TableContainer className='max-h-48 rounded-lg border border-[var(--border-hairline)]'>
                <Table size='small'>
                  <TableHead>
                    <TableRow>
                      <TableCell>Row</TableCell>
                      <TableCell>URL</TableCell>
                      <TableCell>Error</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {result.errors.map((err, idx) => (
                      <TableRow key={idx}>
                        <TableCell>{err.row_number}</TableCell>
                        <TableCell className='max-w-[140px] truncate font-mono text-xs'>
                          {err.original_url || '—'}
                        </TableCell>
                        <TableCell className='text-xs text-red-500'>{err.error}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>
            )}
          </Box>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={handleClose} color='inherit' disabled={uploading || downloadingZip}>
          Close
        </Button>
        <Button
          variant='contained'
          disabled={!selectedFile || uploading}
          onClick={() => void handleUpload()}
          startIcon={uploading ? <CircularProgress size={16} color='inherit' /> : undefined}
        >
          {uploading ? 'Importing...' : 'Import Links'}
        </Button>
      </DialogActions>
    </Dialog>
  )
}
