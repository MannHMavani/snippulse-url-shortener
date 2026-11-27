'use client'

import { useEffect, useMemo, useRef, useState } from 'react'

import Link from 'next/link'

import { Icon } from '@iconify/react/offline'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import Checkbox from '@mui/material/Checkbox'
import Chip from '@mui/material/Chip'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogTitle from '@mui/material/DialogTitle'
import IconButton from '@mui/material/IconButton'
import InputAdornment from '@mui/material/InputAdornment'
import LinearProgress from '@mui/material/LinearProgress'
import MenuItem from '@mui/material/MenuItem'
import Pagination from '@mui/material/Pagination'
import Select from '@mui/material/Select'
import Skeleton from '@mui/material/Skeleton'
import Table from '@mui/material/Table'
import TableBody from '@mui/material/TableBody'
import TableCell from '@mui/material/TableCell'
import TableContainer from '@mui/material/TableContainer'
import TableHead from '@mui/material/TableHead'
import TableRow from '@mui/material/TableRow'
import TextField from '@mui/material/TextField'
import Tooltip from '@mui/material/Tooltip'
import Typography from '@mui/material/Typography'

import { useQueryClient } from '@tanstack/react-query'

import { extractApiErrorMessage } from '@/api/api'
import { claimAnonymousLinksAction, downloadBulkQrZipAction } from '@/api-actions/linkActions'
import { useDebounce } from '@/hooks/useDebounce'
import {
  computeLinkStatus,
  formatDateTime,
  formatNumber,
  formatRelativeTime
} from '@/utils/formatters'
import { loadGuestRecentLinks, removeClaimedGuestLinks } from '@/utils/guestLinks'
import type { GuestRecentLink } from '@/utils/guestLinks'
import { isSafeHttpUrl, truncateDisplayUrl } from '@/utils/urlUtils'
import { useToast } from '@core/hooks/useToast'
import AnalyticsOverviewView from '@menu/components/analytics/AnalyticsOverviewView'
import BulkImportCsvModal from '@menu/components/links/BulkImportCsvModal'
import CreateEditLinkModal from '@menu/components/links/CreateEditLinkModal'
import DeleteLinkDialog from '@menu/components/links/DeleteLinkDialog'
import { useLinkMutations, useLinksList, useTagsList } from '@menu/components/links/hooks/useLinks'
import type {
  BulkLinkAction,
  LinkStatusFilter,
  ShortUrlItem
} from '@menu/components/links/types/linkTypes'
import QrCodeModal from '@menu/components/shortener/QrCodeModal'

const STATUS_CONFIG = {
  active: { label: 'Active', color: 'success' as const },
  paused: { label: 'Paused', color: 'warning' as const },
  scheduled: { label: 'Scheduled', color: 'info' as const },
  expired: { label: 'Expired', color: 'error' as const },
  limit_reached: { label: 'Cap Met', color: 'error' as const }
}

export default function LinkManagementView() {
  const queryClient = useQueryClient()
  const { showToast } = useToast()
  const { updateMutation, bulkMutation } = useLinkMutations()

  const searchInputRef = useRef<HTMLInputElement | null>(null)
  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const [page, setPage] = useState(1)
  const pageSize = 15
  const [searchRaw, setSearchRaw] = useState('')
  const debouncedSearch = useDebounce(searchRaw, 350)
  const [statusFilter, setStatusFilter] = useState<LinkStatusFilter>('all')
  const [tagFilter, setTagFilter] = useState<string>('')
  const { data: availableTags } = useTagsList(true)

  const [selectedIds, setSelectedIds] = useState<number[]>([])
  const [bulkDeleteOpen, setBulkDeleteOpen] = useState(false)
  const [importModalOpen, setImportModalOpen] = useState(false)
  const [exportingZip, setExportingZip] = useState(false)
  const [copiedLinkId, setCopiedLinkId] = useState<number | null>(null)

  const [createModalOpen, setCreateModalOpen] = useState(false)
  const [editingItem, setEditingItem] = useState<ShortUrlItem | null>(null)
  const [deletingItem, setDeletingItem] = useState<ShortUrlItem | null>(null)
  const [qrItem, setQrItem] = useState<ShortUrlItem | null>(null)
  const [claimableLinks, setClaimableLinks] = useState<GuestRecentLink[]>([])
  const [claiming, setClaiming] = useState(false)

  useEffect(() => {
    setClaimableLinks(loadGuestRecentLinks().filter(item => Boolean(item.claim_token)))
    return () => {
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current)
    }
  }, [])

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null
      const isEditable =
        target instanceof HTMLInputElement ||
        target instanceof HTMLTextAreaElement ||
        target instanceof HTMLSelectElement ||
        Boolean(target?.isContentEditable)

      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        searchInputRef.current?.focus()
        return
      }

      if (event.key === '/' && !isEditable && !event.metaKey && !event.ctrlKey && !event.altKey) {
        event.preventDefault()
        searchInputRef.current?.focus()
      }
    }

    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  useEffect(() => {
    setSelectedIds([])
  }, [page, debouncedSearch, statusFilter])

  const handleClaimGuestLinks = async () => {
    if (claimableLinks.length === 0) return
    setClaiming(true)
    try {
      const res = await claimAnonymousLinksAction({
        claims: claimableLinks.map(item => ({
          short_code: item.short_code,
          claim_token: item.claim_token as string
        }))
      })
      const remaining = removeClaimedGuestLinks(res.claimed_codes)
      setClaimableLinks(remaining.filter(item => Boolean(item.claim_token)))
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['links'] }),
        queryClient.invalidateQueries({ queryKey: ['analytics-overview'] })
      ])
      showToast(`Claimed ${res.claimed_count} link(s) to your account.`, 'success')
    } catch (err) {
      showToast(extractApiErrorMessage(err, 'Unable to claim links.'), 'error')
    } finally {
      setClaiming(false)
    }
  }

  const { data, isLoading, isError, error } = useLinksList({
    limit: pageSize,
    offset: (page - 1) * pageSize,
    search: debouncedSearch.trim(),
    status: statusFilter,
    tag: tagFilter || undefined
  })

  const pageItemIds = useMemo(() => (data?.items ?? []).map(item => item.id), [data?.items])
  const allOnPageSelected =
    pageItemIds.length > 0 && pageItemIds.every(id => selectedIds.includes(id))
  const someOnPageSelected =
    selectedIds.length > 0 && !allOnPageSelected && pageItemIds.some(id => selectedIds.includes(id))

  const toggleSelectAll = () => {
    if (allOnPageSelected) {
      setSelectedIds([])
    } else {
      setSelectedIds(pageItemIds)
    }
  }

  const toggleSelectRow = (linkId: number) => {
    setSelectedIds(prev =>
      prev.includes(linkId) ? prev.filter(id => id !== linkId) : [...prev, linkId]
    )
  }

  const handleCopy = async (link: ShortUrlItem) => {
    try {
      await navigator.clipboard.writeText(link.short_url)
      setCopiedLinkId(link.id)
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current)
      copyTimerRef.current = setTimeout(() => setCopiedLinkId(null), 2000)
      showToast('Copied short link.', 'success')
    } catch {
      showToast('Unable to copy automatically.', 'warning')
    }
  }

  const handleToggleActive = async (link: ShortUrlItem) => {
    try {
      await updateMutation.mutateAsync({
        linkId: link.id,
        payload: { is_active: !link.is_active }
      })
      showToast(link.is_active ? 'Link paused.' : 'Link unpaused.', 'success')
    } catch (err) {
      showToast(extractApiErrorMessage(err, 'Failed to update link status.'), 'error')
    }
  }

  const handleBulkAction = async (action: BulkLinkAction) => {
    if (selectedIds.length === 0) return
    try {
      const res = await bulkMutation.mutateAsync({ link_ids: selectedIds, action })
      setSelectedIds([])
      setBulkDeleteOpen(false)
      const pastTense =
        action === 'pause' ? 'Paused' : action === 'resume' ? 'Resumed' : 'Deleted'
      showToast(`${pastTense} ${res.updated_count} link(s).`, 'success')
    } catch (err) {
      showToast(extractApiErrorMessage(err, 'Bulk operation failed.'), 'error')
    }
  }

  const totalPages = data ? Math.max(1, Math.ceil(data.total / pageSize)) : 1

  const renderClickStats = (link: ShortUrlItem, alignRight = false) => {
    const pct =
      link.max_clicks && link.max_clicks > 0
        ? Math.min(100, Math.round((link.click_count / link.max_clicks) * 100))
        : null

    return (
      <Box className={alignRight ? 'flex flex-col items-end' : 'flex flex-col'}>
        <Typography variant='body2' fontWeight={700} className='tabular-nums'>
          {formatNumber(link.click_count)}
          {link.max_clicks !== null && (
            <span className='ml-1 text-xs font-normal text-[var(--text-muted)]'>
              / {formatNumber(link.max_clicks)}
            </span>
          )}
        </Typography>
        {pct !== null && (
          <Tooltip title={`${pct}% of click cap reached`} arrow>
            <LinearProgress
              variant='determinate'
              value={pct}
              color={pct >= 95 ? 'error' : pct >= 75 ? 'warning' : 'primary'}
              sx={{ width: 68, height: 5, borderRadius: 4, mt: 0.5 }}
            />
          </Tooltip>
        )}
      </Box>
    )
  }

  return (
    <Box className='flex flex-col gap-6'>
      <Box className='flex flex-col justify-between gap-3 sm:flex-row sm:items-center'>
        <Box>
          <Typography
            variant='h4'
            fontWeight={800}
            className='editorial-serif'
            color='text.primary'
          >
            Dashboard
          </Typography>
          <Typography variant='body2' color='text.secondary'>
            Manage your shortened links, monitor live traffic, and generate QR codes.
          </Typography>
        </Box>
        <Box className='flex flex-wrap items-center gap-2'>
          <Button
            variant='outlined'
            onClick={() => setImportModalOpen(true)}
            startIcon={<Icon icon='tabler:file-upload' width={18} />}
          >
            Import CSV
          </Button>
          <Button
            component='a'
            href='/api/v1/links/export'
            download='snippulse-links.csv'
            variant='outlined'
            startIcon={<Icon icon='tabler:file-spreadsheet' width={18} />}
          >
            Export CSV
          </Button>
          <Button
            variant='contained'
            onClick={() => setCreateModalOpen(true)}
            startIcon={<Icon icon='tabler:plus' width={18} />}
          >
            New Short Link
          </Button>
        </Box>
      </Box>

      {claimableLinks.length > 0 && (
        <Alert
          severity='info'
          action={
            <Button
              color='inherit'
              size='small'
              disabled={claiming}
              onClick={() => void handleClaimGuestLinks()}
            >
              {claiming ? 'Claiming...' : `Claim ${claimableLinks.length} Link(s)`}
            </Button>
          }
        >
          You created {claimableLinks.length} short link(s) on this browser before signing in.
        </Alert>
      )}

      <AnalyticsOverviewView />

      <Card>
        <CardContent className='p-4 sm:p-5'>
          <Box className='mb-4 flex flex-col justify-between gap-3 sm:flex-row sm:items-center'>
            <Box className='flex flex-1 flex-col gap-2 sm:flex-row sm:items-center'>
              <TextField
                inputRef={searchInputRef}
                fullWidth
                placeholder='Search links by code, title, or destination...'
                value={searchRaw}
                onChange={e => {
                  setSearchRaw(e.target.value)
                  setPage(1)
                }}
                className='sm:max-w-md sm:flex-1'
                sx={{ minWidth: { sm: 220 } }}
                InputProps={{
                  startAdornment: (
                    <InputAdornment position='start'>
                      <Icon icon='tabler:search' width={18} />
                    </InputAdornment>
                  ),
                  endAdornment: (
                    <InputAdornment position='end'>
                      <kbd className='hidden rounded border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--text-muted)] sm:inline-block'>
                        /
                      </kbd>
                    </InputAdornment>
                  )
                }}
              />
              <Select
                size='small'
                value={statusFilter}
                onChange={e => {
                  setStatusFilter(e.target.value as LinkStatusFilter)
                  setPage(1)
                }}
                sx={{ width: { xs: '100%', sm: 160 } }}
              >
                <MenuItem value='all'>All Statuses</MenuItem>
                <MenuItem value='active'>Active</MenuItem>
                <MenuItem value='scheduled'>Scheduled</MenuItem>
                <MenuItem value='paused'>Paused</MenuItem>
                <MenuItem value='expired'>Expired / Capped</MenuItem>
              </Select>
              {availableTags && availableTags.length > 0 && (
                <Select
                  size='small'
                  displayEmpty
                  value={tagFilter}
                  onChange={e => {
                    setTagFilter(e.target.value)
                    setPage(1)
                  }}
                  sx={{ width: { xs: '100%', sm: 170 } }}
                >
                  <MenuItem value=''>All Campaigns</MenuItem>
                  {availableTags.map(t => (
                    <MenuItem key={t.id} value={t.name}>
                      #{t.name}
                    </MenuItem>
                  ))}
                </Select>
              )}
            </Box>

            <Typography variant='caption' color='text.secondary' className='tabular-nums'>
              Total links: {data ? formatNumber(data.total) : '—'}
            </Typography>
          </Box>

          {selectedIds.length > 0 && (
            <Box
              data-testid='bulk-action-bar'
              className='mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--accent-soft-border)] bg-[var(--accent-soft-bg)] px-3.5 py-2.5'
            >
              <Typography variant='body2' fontWeight={600}>
                {selectedIds.length} link(s) selected
              </Typography>
              <Box className='flex flex-wrap items-center gap-2'>
                <Button
                  size='small'
                  variant='outlined'
                  disabled={bulkMutation.isPending}
                  onClick={() => void handleBulkAction('pause')}
                  startIcon={<Icon icon='tabler:pause' width={15} />}
                >
                  Pause
                </Button>
                <Button
                  size='small'
                  variant='outlined'
                  disabled={bulkMutation.isPending}
                  onClick={() => void handleBulkAction('resume')}
                  startIcon={<Icon icon='tabler:play' width={15} />}
                >
                  Resume
                </Button>
                <Button
                  size='small'
                  variant='outlined'
                  color='secondary'
                  disabled={exportingZip}
                  onClick={async () => {
                    setExportingZip(true)
                    try {
                      const blob = await downloadBulkQrZipAction({
                        link_ids: selectedIds,
                        format: 'png',
                        size: 10,
                        preset_logo: 'snippulse'
                      })
                      const url = URL.createObjectURL(blob)
                      const a = document.createElement('a')
                      a.href = url
                      a.download = 'snippulse-qrcodes.zip'
                      document.body.appendChild(a)
                      a.click()
                      document.body.removeChild(a)
                      URL.revokeObjectURL(url)
                      showToast('QR ZIP archive downloaded.', 'success')
                    } catch (err) {
                      showToast(extractApiErrorMessage(err, 'Failed to export QR ZIP.'), 'error')
                    } finally {
                      setExportingZip(false)
                    }
                  }}
                  startIcon={<Icon icon='tabler:file-zip' width={15} />}
                >
                  {exportingZip ? 'Exporting...' : 'Export QRs (.zip)'}
                </Button>
                <Button
                  size='small'
                  variant='outlined'
                  color='error'
                  disabled={bulkMutation.isPending}
                  onClick={() => setBulkDeleteOpen(true)}
                  startIcon={<Icon icon='tabler:trash' width={15} />}
                >
                  Delete
                </Button>
                <Button size='small' variant='text' onClick={() => setSelectedIds([])}>
                  Clear
                </Button>
              </Box>
            </Box>
          )}

          {/* Desktop Table View */}
          <TableContainer sx={{ display: { xs: 'none', md: 'block' } }}>
            <Table
              size='small'
              sx={{
                '& .MuiTableCell-root': {
                  px: { md: 1.25, lg: 1.75 },
                  py: 1.25
                },
                '& .MuiTableCell-paddingCheckbox': {
                  px: 0.75
                }
              }}
            >
              <TableHead>
                <TableRow>
                  <TableCell padding='checkbox'>
                    <Checkbox
                      size='small'
                      checked={allOnPageSelected}
                      indeterminate={someOnPageSelected}
                      onChange={toggleSelectAll}
                      inputProps={{ 'aria-label': 'Select all links on this page' }}
                    />
                  </TableCell>
                  <TableCell>Short Code / Title</TableCell>
                  <TableCell>Original URL</TableCell>
                  <TableCell align='center'>Status</TableCell>
                  <TableCell align='right'>Clicks</TableCell>
                  <TableCell sx={{ display: { md: 'none', lg: 'table-cell' }, whiteSpace: 'nowrap' }}>
                    Created
                  </TableCell>
                  <TableCell align='right' sx={{ whiteSpace: 'nowrap' }}>
                    Actions
                  </TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {isLoading ? (
                  Array.from({ length: 5 }).map((_, i) => (
                    <TableRow key={i}>
                      <TableCell colSpan={7}>
                        <Skeleton height={36} />
                      </TableCell>
                    </TableRow>
                  ))
                ) : isError ? (
                  <TableRow>
                    <TableCell colSpan={7} align='center'>
                      <Typography variant='body2' color='error'>
                        {extractApiErrorMessage(error, 'Error loading links.')}
                      </Typography>
                    </TableCell>
                  </TableRow>
                ) : data?.items.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={7} align='center' sx={{ py: 6 }}>
                      <Box className='flex flex-col items-center gap-2'>
                        <Icon icon='tabler:link-off' width={32} className='text-stone-400' />
                        <Typography variant='body1' fontWeight={600} color='text.secondary'>
                          No short links found.
                        </Typography>
                        <Button
                          size='small'
                          variant='outlined'
                          onClick={() => setCreateModalOpen(true)}
                        >
                          Create your first link
                        </Button>
                      </Box>
                    </TableCell>
                  </TableRow>
                ) : (
                  data?.items.map(link => {
                    const status = STATUS_CONFIG[computeLinkStatus(link)]
                    const isSelected = selectedIds.includes(link.id)
                    const isCopied = copiedLinkId === link.id
                    return (
                      <TableRow key={link.id} hover selected={isSelected}>
                        <TableCell padding='checkbox'>
                          <Checkbox
                            size='small'
                            checked={isSelected}
                            onChange={() => toggleSelectRow(link.id)}
                            inputProps={{ 'aria-label': `Select ${link.short_code}` }}
                          />
                        </TableCell>
                        <TableCell>
                          <Box className='flex min-w-0 flex-col'>
                            <Box className='flex flex-wrap items-center gap-1.5'>
                              {isSafeHttpUrl(link.short_url) ? (
                                <a
                                  href={link.short_url}
                                  target='_blank'
                                  rel='noopener noreferrer'
                                  className='font-mono font-semibold text-[var(--accent-text)] no-underline hover:underline'
                                >
                                  {link.domain ? `${link.domain}/${link.short_code}` : `/${link.short_code}`}
                                </a>
                              ) : (
                                <span className='font-mono font-semibold'>
                                  {link.domain ? `${link.domain}/${link.short_code}` : `/${link.short_code}`}
                                </span>
                              )}
                              {link.domain && (
                                <Chip
                                  label={link.domain}
                                  size='small'
                                  color='secondary'
                                  variant='outlined'
                                  sx={{ height: 20, fontSize: '0.7rem' }}
                                />
                              )}
                              {link.is_custom_alias && (
                                <Chip label='Custom' size='small' variant='outlined' sx={{ height: 20 }} />
                              )}
                              {link.has_password && (
                                <Chip
                                  icon={<Icon icon='tabler:lock' width={11} />}
                                  label='Protected'
                                  size='small'
                                  color='warning'
                                  variant='outlined'
                                  sx={{ height: 20, fontSize: '0.68rem' }}
                                />
                              )}
                              {link.is_one_time && (
                                <Chip
                                  icon={<Icon icon='tabler:flame' width={11} />}
                                  label='Burn'
                                  size='small'
                                  color='error'
                                  variant='outlined'
                                  sx={{ height: 20, fontSize: '0.68rem' }}
                                />
                              )}
                              {(link.og_title || link.og_image_url) && (
                                <Chip
                                  icon={<Icon icon='tabler:share' width={11} />}
                                  label='OG'
                                  size='small'
                                  color='info'
                                  variant='outlined'
                                  sx={{ height: 20, fontSize: '0.68rem' }}
                                />
                              )}
                              {link.routing_mode === 'smart' && (
                                <Chip
                                  icon={<Icon icon='tabler:route' width={11} />}
                                  label='Smart'
                                  size='small'
                                  color='secondary'
                                  variant='outlined'
                                  sx={{ height: 20, fontSize: '0.68rem' }}
                                />
                              )}
                              {link.routing_mode === 'ab_test' && (
                                <Chip
                                  icon={<Icon icon='tabler:git-fork' width={11} />}
                                  label='A/B'
                                  size='small'
                                  color='secondary'
                                  variant='outlined'
                                  sx={{ height: 20, fontSize: '0.68rem' }}
                                />
                              )}
                              {(link.tags || []).map(t => (
                                <Chip
                                  key={t.id}
                                  label={`#${t.name}`}
                                  size='small'
                                  onClick={() => {
                                    setTagFilter(t.name)
                                    setPage(1)
                                  }}
                                  sx={{ height: 20, fontSize: '0.68rem' }}
                                />
                              ))}
                            </Box>
                            {link.title && (
                              <Typography variant='caption' color='text.secondary' noWrap>
                                {link.title}
                              </Typography>
                            )}
                          </Box>
                        </TableCell>

                        <TableCell>
                          <Tooltip title={link.original_url} arrow>
                            <Typography
                              variant='body2'
                              noWrap
                              className='max-w-[145px] font-mono text-xs lg:max-w-[220px] xl:max-w-xs'
                            >
                              {truncateDisplayUrl(link.original_url, 44)}
                            </Typography>
                          </Tooltip>
                        </TableCell>

                        <TableCell align='center' sx={{ whiteSpace: 'nowrap' }}>
                          <Chip label={status.label} color={status.color} size='small' />
                        </TableCell>

                        <TableCell align='right' sx={{ whiteSpace: 'nowrap' }}>
                          {renderClickStats(link, true)}
                        </TableCell>

                        <TableCell sx={{ display: { md: 'none', lg: 'table-cell' }, whiteSpace: 'nowrap' }}>
                          <Tooltip title={formatDateTime(link.created_at)} arrow>
                            <Typography variant='caption' color='text.secondary' className='whitespace-nowrap tabular-nums'>
                              {formatRelativeTime(link.created_at)}
                            </Typography>
                          </Tooltip>
                        </TableCell>

                        <TableCell align='right' sx={{ whiteSpace: 'nowrap' }}>
                          <Box className='flex items-center justify-end gap-0.5'>
                            <Tooltip title={isCopied ? 'Copied' : 'Copy short link'}>
                              <IconButton
                                size='small'
                                color={isCopied ? 'success' : 'default'}
                                onClick={() => void handleCopy(link)}
                              >
                                <Icon icon={isCopied ? 'tabler:check' : 'tabler:copy'} width={18} />
                              </IconButton>
                            </Tooltip>
                            <Tooltip title='QR Code'>
                              <IconButton size='small' onClick={() => setQrItem(link)}>
                                <Icon icon='tabler:qrcode' width={18} />
                              </IconButton>
                            </Tooltip>
                            <Tooltip title='View Analytics'>
                              <IconButton
                                size='small'
                                component={Link}
                                href={`/dashboard/links/${link.id}`}
                              >
                                <Icon icon='tabler:chart-bar' width={18} />
                              </IconButton>
                            </Tooltip>
                            <Tooltip title={link.is_active ? 'Pause link' : 'Unpause link'}>
                              <IconButton
                                size='small'
                                onClick={() => void handleToggleActive(link)}
                              >
                                <Icon
                                  icon={link.is_active ? 'tabler:pause' : 'tabler:play'}
                                  width={18}
                                />
                              </IconButton>
                            </Tooltip>
                            <Tooltip title='Edit destination & rules'>
                              <IconButton size='small' onClick={() => setEditingItem(link)}>
                                <Icon icon='tabler:edit' width={18} />
                              </IconButton>
                            </Tooltip>
                            <Tooltip title='Delete link'>
                              <IconButton
                                size='small'
                                color='error'
                                onClick={() => setDeletingItem(link)}
                              >
                                <Icon icon='tabler:trash' width={18} />
                              </IconButton>
                            </Tooltip>
                          </Box>
                        </TableCell>
                      </TableRow>
                    )
                  })
                )}
              </TableBody>
            </Table>
          </TableContainer>

          {/* Mobile Card View */}
          <Box sx={{ display: { xs: 'flex', md: 'none' } }} className='flex-col gap-3'>
            {isLoading ? (
              Array.from({ length: 3 }).map((_, i) => (
                <Skeleton key={i} variant='rounded' height={116} />
              ))
            ) : isError ? (
              <Alert severity='error'>
                {extractApiErrorMessage(error, 'Error loading links.')}
              </Alert>
            ) : data?.items.length === 0 ? (
              <Box className='flex flex-col items-center gap-2 py-8 text-center'>
                <Icon icon='tabler:link-off' width={32} className='text-stone-400' />
                <Typography variant='body1' fontWeight={600} color='text.secondary'>
                  No short links found.
                </Typography>
                <Button size='small' variant='outlined' onClick={() => setCreateModalOpen(true)}>
                  Create your first link
                </Button>
              </Box>
            ) : (
              data?.items.map(link => {
                const status = STATUS_CONFIG[computeLinkStatus(link)]
                const isSelected = selectedIds.includes(link.id)
                const isCopied = copiedLinkId === link.id
                return (
                  <Box
                    key={link.id}
                    className='rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3.5'
                  >
                    <Box className='flex items-start justify-between gap-2'>
                      <Box className='flex min-w-0 items-center gap-1'>
                        <Checkbox
                          size='small'
                          checked={isSelected}
                          onChange={() => toggleSelectRow(link.id)}
                          inputProps={{ 'aria-label': `Select ${link.short_code}` }}
                          sx={{ p: 0.5 }}
                        />
                        <Box className='min-w-0'>
                          {isSafeHttpUrl(link.short_url) ? (
                            <a
                              href={link.short_url}
                              target='_blank'
                              rel='noopener noreferrer'
                              className='block truncate font-mono text-sm font-semibold text-[var(--accent-text)] no-underline hover:underline'
                            >
                              {link.domain ? `${link.domain}/${link.short_code}` : `/${link.short_code}`}
                            </a>
                          ) : (
                            <span className='font-mono text-sm font-semibold'>
                              {link.domain ? `${link.domain}/${link.short_code}` : `/${link.short_code}`}
                            </span>
                          )}
                          {link.title && (
                            <Typography variant='caption' color='text.secondary' noWrap display='block'>
                              {link.title}
                            </Typography>
                          )}
                          <Box className='mt-1 flex flex-wrap gap-1'>
                            {link.is_custom_alias && (
                              <Chip label='Custom' size='small' variant='outlined' sx={{ height: 18, fontSize: '0.65rem' }} />
                            )}
                            {link.has_password && (
                              <Chip
                                icon={<Icon icon='tabler:lock' width={11} />}
                                label='Protected'
                                size='small'
                                color='warning'
                                variant='outlined'
                                sx={{ height: 18, fontSize: '0.65rem' }}
                              />
                            )}
                            {link.is_one_time && (
                              <Chip
                                icon={<Icon icon='tabler:flame' width={11} />}
                                label='Burn'
                                size='small'
                                color='error'
                                variant='outlined'
                                sx={{ height: 18, fontSize: '0.65rem' }}
                              />
                            )}
                            {(link.og_title || link.og_image_url) && (
                              <Chip
                                icon={<Icon icon='tabler:share' width={11} />}
                                label='OG'
                                size='small'
                                color='info'
                                variant='outlined'
                                sx={{ height: 18, fontSize: '0.65rem' }}
                              />
                            )}
                          </Box>
                        </Box>
                      </Box>
                      <Chip label={status.label} color={status.color} size='small' />
                    </Box>

                    <Typography
                      variant='caption'
                      color='text.secondary'
                      display='block'
                      noWrap
                      className='mt-2 font-mono'
                    >
                      {truncateDisplayUrl(link.original_url, 48)}
                    </Typography>

                    <Box className='mt-3 flex items-center justify-between gap-2'>
                      {renderClickStats(link, false)}
                      <Tooltip title={formatDateTime(link.created_at)} arrow>
                        <Typography variant='caption' color='text.secondary' className='tabular-nums'>
                          {formatRelativeTime(link.created_at)}
                        </Typography>
                      </Tooltip>
                    </Box>

                    <Box className='mt-2 flex flex-wrap items-center justify-end gap-1 border-t border-[var(--border-hairline)] pt-2'>
                      <IconButton
                        size='small'
                        color={isCopied ? 'success' : 'default'}
                        onClick={() => void handleCopy(link)}
                        aria-label='Copy short link'
                      >
                        <Icon icon={isCopied ? 'tabler:check' : 'tabler:copy'} width={18} />
                      </IconButton>
                      <IconButton size='small' onClick={() => setQrItem(link)} aria-label='QR Code'>
                        <Icon icon='tabler:qrcode' width={18} />
                      </IconButton>
                      <IconButton
                        size='small'
                        component={Link}
                        href={`/dashboard/links/${link.id}`}
                        aria-label='View Analytics'
                      >
                        <Icon icon='tabler:chart-bar' width={18} />
                      </IconButton>
                      <IconButton
                        size='small'
                        onClick={() => void handleToggleActive(link)}
                        aria-label={link.is_active ? 'Pause link' : 'Unpause link'}
                      >
                        <Icon icon={link.is_active ? 'tabler:pause' : 'tabler:play'} width={18} />
                      </IconButton>
                      <IconButton size='small' onClick={() => setEditingItem(link)} aria-label='Edit link'>
                        <Icon icon='tabler:edit' width={18} />
                      </IconButton>
                      <IconButton
                        size='small'
                        color='error'
                        onClick={() => setDeletingItem(link)}
                        aria-label='Delete link'
                      >
                        <Icon icon='tabler:trash' width={18} />
                      </IconButton>
                    </Box>
                  </Box>
                )
              })
            )}
          </Box>

          {totalPages > 1 && (
            <Box className='mt-4 flex justify-center'>
              <Pagination
                count={totalPages}
                page={page}
                onChange={(_, p) => setPage(p)}
                color='primary'
              />
            </Box>
          )}
        </CardContent>
      </Card>

      <CreateEditLinkModal
        open={createModalOpen || Boolean(editingItem)}
        onClose={() => {
          setCreateModalOpen(false)
          setEditingItem(null)
        }}
        editingLink={editingItem}
      />

      <DeleteLinkDialog link={deletingItem} onClose={() => setDeletingItem(null)} />

      <Dialog open={bulkDeleteOpen} onClose={() => setBulkDeleteOpen(false)} maxWidth='xs' fullWidth>
        <DialogTitle>Delete {selectedIds.length} Selected Link(s)?</DialogTitle>
        <DialogContent>
          <Typography variant='body2' color='text.secondary'>
            Selected short URLs will immediately stop redirecting. This action cannot be undone from
            the dashboard.
          </Typography>
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2 }}>
          <Button onClick={() => setBulkDeleteOpen(false)} color='inherit'>
            Cancel
          </Button>
          <Button
            variant='contained'
            color='error'
            disabled={bulkMutation.isPending}
            onClick={() => void handleBulkAction('delete')}
          >
            {bulkMutation.isPending ? 'Deleting...' : 'Delete Selected'}
          </Button>
        </DialogActions>
      </Dialog>

      {qrItem && (
        <QrCodeModal
          open={Boolean(qrItem)}
          onClose={() => setQrItem(null)}
          shortCode={qrItem.short_code}
          shortUrl={qrItem.short_url}
          linkId={qrItem.id}
        />
      )}

      <BulkImportCsvModal
        open={importModalOpen}
        onClose={() => setImportModalOpen(false)}
      />
    </Box>
  )
}
