'use client'

import { useState } from 'react'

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
import InputAdornment from '@mui/material/InputAdornment'
import Table from '@mui/material/Table'
import TableBody from '@mui/material/TableBody'
import TableCell from '@mui/material/TableCell'
import TableContainer from '@mui/material/TableContainer'
import TableHead from '@mui/material/TableHead'
import TableRow from '@mui/material/TableRow'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'

import {
  useAdminReports,
  useModerateReport,
  useSafetyScan
} from '@menu/components/admin/hooks/useAdminModeration'
import type {
  AdminAbuseReportItem,
  ModerateReportRequest,
  SafetyScanResponse
} from '@menu/components/admin/types/adminTypes'
import { formatDateTime } from '@/utils/formatters'

const STATUS_FILTERS = [
  { id: 'open', label: 'Open' },
  { id: 'resolved', label: 'Resolved' },
  { id: 'dismissed', label: 'Dismissed' },
  { id: 'all', label: 'All' }
]

export default function AbuseQueueTab() {
  const [statusFilter, setStatusFilter] = useState('open')
  const [searchTerm, setSearchTerm] = useState('')
  const [selectedReport, setSelectedReport] = useState<AdminAbuseReportItem | null>(null)
  const [actionToApply, setActionToApply] = useState<ModerateReportRequest['action'] | null>(null)
  const [resolutionNote, setResolutionNote] = useState('')
  const [scanResult, setScanResult] = useState<{ [reportId: number]: SafetyScanResponse }>({})
  const [scanningId, setScanningId] = useState<number | null>(null)

  const { data, isLoading, isError, error } = useAdminReports({
    status: statusFilter,
    search: searchTerm || undefined,
    limit: 50
  })

  const moderateMutation = useModerateReport()
  const safetyScanMutation = useSafetyScan()

  const handleOpenAction = (
    report: AdminAbuseReportItem,
    action: ModerateReportRequest['action']
  ) => {
    setSelectedReport(report)
    setActionToApply(action)
    setResolutionNote(
      action === 'pause_and_resolve'
        ? 'Verified malicious or policy-violating content.'
        : action === 'delete_and_block'
          ? 'Severe abuse: short link purged and destination domain added to blocklist.'
          : 'Report investigated and dismissed as a false positive.'
    )
  }

  const handleCloseDialog = () => {
    setSelectedReport(null)
    setActionToApply(null)
    setResolutionNote('')
  }

  const handleConfirmAction = async () => {
    if (!selectedReport || !actionToApply) return
    try {
      await moderateMutation.mutateAsync({
        reportId: selectedReport.id,
        payload: {
          action: actionToApply,
          resolution_note: resolutionNote.trim() || undefined
        }
      })
      handleCloseDialog()
    } catch {
      // Handled by react-query / error state
    }
  }

  const handleInlineScan = async (report: AdminAbuseReportItem) => {
    setScanningId(report.id)
    try {
      const res = await safetyScanMutation.mutateAsync({
        report_id: report.id,
        bypass_cache: true
      })
      setScanResult(prev => ({ ...prev, [report.id]: res }))
    } catch (err) {
      console.error('Safety scan failed', err)
    } finally {
      setScanningId(null)
    }
  }

  return (
    <Box className='flex flex-col gap-4'>
      {/* Controls Bar */}
      <Box className='flex flex-wrap items-center justify-between gap-3'>
        <Box className='flex items-center gap-1.5'>
          {STATUS_FILTERS.map(f => {
            const active = statusFilter === f.id
            return (
              <Button
                key={f.id}
                size='small'
                variant={active ? 'contained' : 'outlined'}
                onClick={() => setStatusFilter(f.id)}
                sx={{
                  borderRadius: 2,
                  textTransform: 'none',
                  fontSize: 13,
                  fontWeight: 600,
                  bgcolor: active ? 'primary.main' : 'transparent',
                  color: active ? 'white' : 'text.secondary',
                  borderColor: active ? 'primary.main' : 'divider'
                }}
              >
                {f.label}
              </Button>
            )
          })}
        </Box>

        <TextField
          size='small'
          placeholder='Search code, reason, URL...'
          value={searchTerm}
          onChange={e => setSearchTerm(e.target.value)}
          sx={{ width: { xs: '100%', sm: 260 } }}
          InputProps={{
            startAdornment: (
              <InputAdornment position='start'>
                <Icon icon='tabler:search' width={16} />
              </InputAdornment>
            )
          }}
        />
      </Box>

      {isError && (
        <Alert severity='error'>
          {(error as Error)?.message || 'Failed to load abuse reports.'}
        </Alert>
      )}

      {/* Reports Table (Desktop) */}
      <TableContainer
        sx={{
          display: { xs: 'none', md: 'block' },
          border: '1px solid',
          borderColor: 'divider',
          borderRadius: 2.5,
          bgcolor: 'background.paper',
          overflowX: 'auto'
        }}
      >
        <Table size='small'>
          <TableHead>
            <TableRow sx={{ bgcolor: 'action.hover' }}>
              <TableCell sx={{ fontWeight: 700, fontSize: 12 }}>Short Code</TableCell>
              <TableCell sx={{ fontWeight: 700, fontSize: 12 }}>Reason & Details</TableCell>
              <TableCell sx={{ fontWeight: 700, fontSize: 12 }}>Destination URL</TableCell>
              <TableCell sx={{ fontWeight: 700, fontSize: 12 }}>Status</TableCell>
              <TableCell sx={{ fontWeight: 700, fontSize: 12 }}>Threat Scan</TableCell>
              <TableCell sx={{ fontWeight: 700, fontSize: 12, textAlign: 'right' }}>
                Actions
              </TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {isLoading ? (
              <TableRow>
                <TableCell colSpan={6} align='center' sx={{ py: 6 }}>
                  <CircularProgress size={28} />
                </TableCell>
              </TableRow>
            ) : !data?.items.length ? (
              <TableRow>
                <TableCell colSpan={6} align='center' sx={{ py: 6 }}>
                  <Box className='flex flex-col items-center justify-center gap-1.5'>
                    <Icon icon='tabler:shield-check' width={36} className='text-emerald-500' />
                    <Typography variant='body2' fontWeight={600} color='text.primary'>
                      No abuse reports found
                    </Typography>
                    <Typography variant='caption' color='text.secondary'>
                      The moderation queue is currently clear for this filter.
                    </Typography>
                  </Box>
                </TableCell>
              </TableRow>
            ) : (
              data.items.map(rep => {
                const scan = scanResult[rep.id]
                const isScanning = scanningId === rep.id
                return (
                  <TableRow key={rep.id} hover sx={{ '&:last-child td': { borderBottom: 0 } }}>
                    {/* Short Code & Siblings */}
                    <TableCell>
                      <Box className='flex flex-col gap-0.5'>
                        <Box className='flex items-center gap-1.5'>
                          <Typography variant='body2' fontWeight={700} fontFamily='monospace'>
                            {rep.short_code}
                          </Typography>
                          {rep.open_sibling_count > 1 && (
                            <Chip
                              label={`${rep.open_sibling_count} open reports`}
                              size='small'
                              color='warning'
                              sx={{ height: 18, fontSize: 10, fontWeight: 700 }}
                            />
                          )}
                        </Box>
                        <Typography variant='caption' color='text.secondary'>
                          {formatDateTime(rep.created_at)}
                        </Typography>
                      </Box>
                    </TableCell>

                    {/* Reason & Details */}
                    <TableCell sx={{ maxWidth: 220 }}>
                      <Box className='flex flex-col gap-0.5'>
                        <Chip
                          label={rep.reason.toUpperCase()}
                          size='small'
                          sx={{
                            alignSelf: 'flex-start',
                            height: 20,
                            fontSize: 10,
                            fontWeight: 700,
                            bgcolor:
                              rep.reason === 'phishing'
                                ? 'error.light'
                                : rep.reason === 'malware'
                                  ? 'error.main'
                                  : 'warning.light',
                            color:
                              rep.reason === 'malware' ? 'common.white' : 'text.primary'
                          }}
                        />
                        {rep.details && (
                          <Typography
                            variant='caption'
                            color='text.secondary'
                            className='line-clamp-2'
                          >
                            {rep.details}
                          </Typography>
                        )}
                      </Box>
                    </TableCell>

                    {/* Destination URL */}
                    <TableCell sx={{ maxWidth: 280 }}>
                      <Box className='flex flex-col gap-0.5'>
                        <Typography
                          variant='caption'
                          component='code'
                          className='block truncate rounded bg-[var(--code-bg)] px-1.5 py-0.5 font-mono text-[11px]'
                          sx={{ color: 'text.primary' }}
                        >
                          {rep.link_original_url || '(Link no longer exists)'}
                        </Typography>
                        {rep.link_is_active === false && (
                          <Typography
                            variant='caption'
                            color='warning.main'
                            fontWeight={600}
                          >
                            [Link Paused]
                          </Typography>
                        )}
                        {rep.link_deleted && (
                          <Typography
                            variant='caption'
                            color='error.main'
                            fontWeight={600}
                          >
                            [Link Deleted]
                          </Typography>
                        )}
                      </Box>
                    </TableCell>

                    {/* Status */}
                    <TableCell>
                      <Chip
                        label={rep.status.toUpperCase()}
                        size='small'
                        color={
                          rep.status === 'open'
                            ? 'warning'
                            : rep.status === 'resolved'
                              ? 'success'
                              : 'default'
                        }
                        sx={{ height: 20, fontSize: 10, fontWeight: 700 }}
                      />
                      {rep.reviewed_at && (
                        <Typography
                          variant='caption'
                          color='text.secondary'
                          display='block'
                          sx={{ fontSize: 10, mt: 0.5 }}
                        >
                          By: {rep.reviewed_by_email || 'Admin'}
                        </Typography>
                      )}
                    </TableCell>

                    {/* Threat Scan Badge / Trigger */}
                    <TableCell>
                      {scan ? (
                        <Chip
                          icon={
                            <Icon
                              icon={scan.safe ? 'tabler:shield-check' : 'tabler:alert-triangle'}
                              width={14}
                            />
                          }
                          label={
                            scan.safe
                              ? 'Clean'
                              : `Threat: ${scan.threat_types.join(', ') || scan.blocked_by}`
                          }
                          size='small'
                          color={scan.safe ? 'success' : 'error'}
                          sx={{ height: 22, fontSize: 11, fontWeight: 600 }}
                        />
                      ) : (
                        <Button
                          size='small'
                          variant='outlined'
                          disabled={isScanning || !rep.link_original_url}
                          onClick={() => handleInlineScan(rep)}
                          startIcon={
                            isScanning ? (
                              <CircularProgress size={12} />
                            ) : (
                              <Icon icon='tabler:scan' width={14} />
                            )
                          }
                          sx={{
                            fontSize: 11,
                            textTransform: 'none',
                            py: 0.25,
                            px: 1,
                            borderRadius: 1.5
                          }}
                        >
                          Scan Threat
                        </Button>
                      )}
                    </TableCell>

                    {/* Actions */}
                    <TableCell align='right'>
                      {rep.status === 'open' ? (
                        <Box className='flex items-center justify-end gap-1'>
                          <Button
                            size='small'
                            variant='contained'
                            color='warning'
                            onClick={() => handleOpenAction(rep, 'pause_and_resolve')}
                            sx={{
                              fontSize: 11,
                              textTransform: 'none',
                              py: 0.25,
                              px: 1,
                              borderRadius: 1.5,
                              fontWeight: 600
                            }}
                          >
                            Pause
                          </Button>
                          <Button
                            size='small'
                            variant='outlined'
                            color='error'
                            onClick={() => handleOpenAction(rep, 'delete_and_block')}
                            sx={{
                              fontSize: 11,
                              textTransform: 'none',
                              py: 0.25,
                              px: 1,
                              borderRadius: 1.5,
                              fontWeight: 600
                            }}
                          >
                            Block
                          </Button>
                          <Button
                            size='small'
                            variant='text'
                            onClick={() => handleOpenAction(rep, 'dismiss')}
                            sx={{
                              fontSize: 11,
                              textTransform: 'none',
                              py: 0.25,
                              px: 1,
                              color: 'text.secondary'
                            }}
                          >
                            Dismiss
                          </Button>
                        </Box>
                      ) : (
                        <Typography variant='caption' color='text.secondary'>
                          Reviewed
                        </Typography>
                      )}
                    </TableCell>
                  </TableRow>
                )
              })
            )}
          </TableBody>
        </Table>
      </TableContainer>

      {/* Reports Cards (Mobile & Tablet < md) */}
      <Box sx={{ display: { xs: 'flex', md: 'none' } }} className='flex-col gap-3'>
        {isLoading ? (
          <Box className='flex justify-center py-8'>
            <CircularProgress size={28} />
          </Box>
        ) : !data?.items.length ? (
          <Box className='flex flex-col items-center justify-center gap-1.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] py-8 text-center'>
            <Icon icon='tabler:shield-check' width={36} className='text-emerald-500' />
            <Typography variant='body2' fontWeight={600} color='text.primary'>
              No abuse reports found
            </Typography>
            <Typography variant='caption' color='text.secondary'>
              The moderation queue is currently clear for this filter.
            </Typography>
          </Box>
        ) : (
          data.items.map(rep => {
            const scan = scanResult[rep.id]
            const isScanning = scanningId === rep.id
            return (
              <Box
                key={rep.id}
                data-testid={`abuse-report-card-${rep.id}`}
                className='rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3.5'
              >
                <Box className='flex flex-wrap items-start justify-between gap-2'>
                  <Box className='flex min-w-0 flex-wrap items-center gap-1.5'>
                    <Typography variant='body2' fontWeight={700} fontFamily='monospace'>
                      {rep.short_code}
                    </Typography>
                    {rep.open_sibling_count > 1 && (
                      <Chip
                        label={`${rep.open_sibling_count} open`}
                        size='small'
                        color='warning'
                        sx={{ height: 18, fontSize: 10, fontWeight: 700 }}
                      />
                    )}
                    <Chip
                      label={rep.reason.toUpperCase()}
                      size='small'
                      sx={{
                        height: 20,
                        fontSize: 10,
                        fontWeight: 700,
                        bgcolor:
                          rep.reason === 'phishing'
                            ? 'error.light'
                            : rep.reason === 'malware'
                              ? 'error.main'
                              : 'warning.light',
                        color: rep.reason === 'malware' ? 'common.white' : 'text.primary'
                      }}
                    />
                  </Box>
                  <Chip
                    label={rep.status.toUpperCase()}
                    size='small'
                    color={
                      rep.status === 'open'
                        ? 'warning'
                        : rep.status === 'resolved'
                          ? 'success'
                          : 'default'
                    }
                    sx={{ height: 20, fontSize: 10, fontWeight: 700 }}
                  />
                </Box>

                {rep.details && (
                  <Typography variant='caption' color='text.secondary' display='block' className='mt-1.5'>
                    {rep.details}
                  </Typography>
                )}

                <Typography
                  variant='caption'
                  component='code'
                  className='mt-2 block break-all rounded bg-[var(--code-bg)] px-1.5 py-1 font-mono text-[11px]'
                  sx={{ color: 'text.primary' }}
                >
                  {rep.link_original_url || '(Link no longer exists)'}
                </Typography>

                <Box className='mt-2 flex flex-wrap items-center justify-between gap-2 text-xs'>
                  <Typography variant='caption' color='text.secondary'>
                    {formatDateTime(rep.created_at)}
                  </Typography>
                  {scan ? (
                    <Chip
                      icon={
                        <Icon
                          icon={scan.safe ? 'tabler:shield-check' : 'tabler:alert-triangle'}
                          width={14}
                        />
                      }
                      label={
                        scan.safe
                          ? 'Clean'
                          : `Threat: ${scan.threat_types.join(', ') || scan.blocked_by}`
                      }
                      size='small'
                      color={scan.safe ? 'success' : 'error'}
                      sx={{ height: 22, fontSize: 11, fontWeight: 600 }}
                    />
                  ) : (
                    <Button
                      size='small'
                      variant='outlined'
                      disabled={isScanning || !rep.link_original_url}
                      onClick={() => handleInlineScan(rep)}
                      startIcon={
                        isScanning ? <CircularProgress size={12} /> : <Icon icon='tabler:scan' width={14} />
                      }
                      sx={{ fontSize: 11, textTransform: 'none', py: 0.25, px: 1, borderRadius: 1.5 }}
                    >
                      Scan Threat
                    </Button>
                  )}
                </Box>

                <Box className='mt-2.5 flex flex-wrap items-center justify-end gap-1.5 border-t border-[var(--border-hairline)] pt-2'>
                  {rep.status === 'open' ? (
                    <>
                      <Button
                        size='small'
                        variant='contained'
                        color='warning'
                        onClick={() => handleOpenAction(rep, 'pause_and_resolve')}
                        sx={{ fontSize: 11, textTransform: 'none', py: 0.25, px: 1.25, borderRadius: 1.5, fontWeight: 600 }}
                      >
                        Pause
                      </Button>
                      <Button
                        size='small'
                        variant='outlined'
                        color='error'
                        onClick={() => handleOpenAction(rep, 'delete_and_block')}
                        sx={{ fontSize: 11, textTransform: 'none', py: 0.25, px: 1.25, borderRadius: 1.5, fontWeight: 600 }}
                      >
                        Block
                      </Button>
                      <Button
                        size='small'
                        variant='text'
                        onClick={() => handleOpenAction(rep, 'dismiss')}
                        sx={{ fontSize: 11, textTransform: 'none', py: 0.25, px: 1.25, color: 'text.secondary' }}
                      >
                        Dismiss
                      </Button>
                    </>
                  ) : (
                    <Typography variant='caption' color='text.secondary'>
                      Reviewed {rep.reviewed_by_email ? `by ${rep.reviewed_by_email}` : ''}
                    </Typography>
                  )}
                </Box>
              </Box>
            )
          })
        )}
      </Box>

      {/* Confirmation & Note Modal */}
      <Dialog open={Boolean(selectedReport && actionToApply)} onClose={handleCloseDialog} maxWidth='sm' fullWidth>
        <DialogTitle sx={{ fontWeight: 700, pb: 1 }}>
          {actionToApply === 'pause_and_resolve' && 'Pause Short Link & Resolve Report'}
          {actionToApply === 'delete_and_block' && 'Purge Link & Block Destination Domain'}
          {actionToApply === 'dismiss' && 'Dismiss Abuse Report'}
        </DialogTitle>
        <DialogContent className='flex flex-col gap-3 pt-2'>
          <Typography variant='body2' color='text.secondary'>
            {actionToApply === 'pause_and_resolve' &&
              `This will pause short link "${selectedReport?.short_code}", evict its redirect cache, and resolve all open reports for this code.`}
            {actionToApply === 'delete_and_block' &&
              `This will permanently purge short link "${selectedReport?.short_code}", add its destination domain to the Blocklist, and resolve all open reports.`}
            {actionToApply === 'dismiss' &&
              `This will mark this report and sibling open reports for "${selectedReport?.short_code}" as dismissed. The link remains active.`}
          </Typography>

          <TextField
            label='Resolution Note'
            placeholder='Optional rationale for the audit log...'
            multiline
            rows={2}
            value={resolutionNote}
            onChange={e => setResolutionNote(e.target.value)}
            fullWidth
          />

          {moderateMutation.isError && (
            <Alert severity='error'>
              {(moderateMutation.error as Error)?.message || 'Failed to apply moderation action.'}
            </Alert>
          )}
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2.5 }}>
          <Button onClick={handleCloseDialog} color='inherit' disabled={moderateMutation.isPending}>
            Cancel
          </Button>
          <Button
            variant='contained'
            color={
              actionToApply === 'delete_and_block'
                ? 'error'
                : actionToApply === 'pause_and_resolve'
                  ? 'warning'
                  : 'primary'
            }
            onClick={handleConfirmAction}
            disabled={moderateMutation.isPending}
            startIcon={moderateMutation.isPending ? <CircularProgress size={16} /> : null}
          >
            Confirm Action
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  )
}
