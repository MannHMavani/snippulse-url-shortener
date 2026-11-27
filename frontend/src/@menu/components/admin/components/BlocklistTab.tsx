'use client'

import { useState } from 'react'

import { Icon } from '@iconify/react/offline'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import CircularProgress from '@mui/material/CircularProgress'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogTitle from '@mui/material/DialogTitle'
import FormControlLabel from '@mui/material/FormControlLabel'
import InputAdornment from '@mui/material/InputAdornment'
import Switch from '@mui/material/Switch'
import Table from '@mui/material/Table'
import TableBody from '@mui/material/TableBody'
import TableCell from '@mui/material/TableCell'
import TableContainer from '@mui/material/TableContainer'
import TableHead from '@mui/material/TableHead'
import TableRow from '@mui/material/TableRow'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'

import {
  useAddBlockedDomain,
  useBlockedDomains,
  useRemoveBlockedDomain
} from '@menu/components/admin/hooks/useAdminModeration'
import type { BlockedDomainItem } from '@menu/components/admin/types/adminTypes'
import { formatDateTime } from '@/utils/formatters'

export default function BlocklistTab() {
  const [domainInput, setDomainInput] = useState('')
  const [reasonInput, setReasonInput] = useState('')
  const [pauseExisting, setPauseExisting] = useState(true)
  const [searchTerm, setSearchTerm] = useState('')
  const [selectedToDelete, setSelectedToDelete] = useState<BlockedDomainItem | null>(null)
  const [actionSuccessMsg, setActionSuccessMsg] = useState<string | null>(null)

  const { data, isLoading, isError, error } = useBlockedDomains({
    search: searchTerm || undefined,
    limit: 50
  })

  const addMutation = useAddBlockedDomain()
  const removeMutation = useRemoveBlockedDomain()

  const handleAddDomain = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!domainInput.trim()) return
    setActionSuccessMsg(null)
    try {
      const res = await addMutation.mutateAsync({
        domain: domainInput.trim(),
        reason: reasonInput.trim() || undefined,
        pause_existing_links: pauseExisting
      })
      setDomainInput('')
      setReasonInput('')
      const pausedMsg =
        res.paused_links_count > 0
          ? ` (${res.paused_links_count} active link${res.paused_links_count > 1 ? 's' : ''} paused)`
          : ''
      setActionSuccessMsg(`Domain "${res.domain.domain}" added to blocklist${pausedMsg}.`)
    } catch {
      // Error handled via addMutation.isError
    }
  }

  const handleConfirmDelete = async () => {
    if (!selectedToDelete) return
    try {
      await removeMutation.mutateAsync(selectedToDelete.id)
      setSelectedToDelete(null)
      setActionSuccessMsg(`Domain "${selectedToDelete.domain}" removed from blocklist.`)
    } catch {
      // Error handled via removeMutation.isError
    }
  }

  return (
    <Box className='flex flex-col gap-5'>
      {/* Add Domain Card */}
      <Card
        sx={{
          border: '1px solid',
          borderColor: 'divider',
          boxShadow: 'none',
          borderRadius: 2.5
        }}
      >
        <CardContent className='flex flex-col gap-3 p-5'>
          <Typography variant='subtitle1' fontWeight={700}>
            Add Blocked Domain
          </Typography>
          <Typography variant='caption' color='text.secondary'>
            Prevent creation of short links redirecting to malicious, phishing, or disallowed
            domains. Subdomains are automatically blocked as well.
          </Typography>

          <Box
            component='form'
            onSubmit={handleAddDomain}
            className='flex flex-col gap-3 pt-1 sm:flex-row sm:items-center'
          >
            <TextField
              size='small'
              label='Domain Name'
              placeholder='example-scam.com'
              value={domainInput}
              onChange={e => setDomainInput(e.target.value)}
              required
              sx={{ flex: 1.2 }}
            />
            <TextField
              size='small'
              label='Reason / Reference'
              placeholder='Phishing campaign #42'
              value={reasonInput}
              onChange={e => setReasonInput(e.target.value)}
              sx={{ flex: 1.5 }}
            />
            <Button
              type='submit'
              variant='contained'
              disabled={addMutation.isPending || !domainInput.trim()}
              startIcon={
                addMutation.isPending ? (
                  <CircularProgress size={16} />
                ) : (
                  <Icon icon='tabler:ban' width={16} />
                )
              }
              sx={{
                bgcolor: 'error.main',
                '&:hover': { bgcolor: 'error.dark' },
                textTransform: 'none',
                fontWeight: 600,
                whiteSpace: 'nowrap'
              }}
            >
              Block Domain
            </Button>
          </Box>

          <FormControlLabel
            control={
              <Switch
                size='small'
                checked={pauseExisting}
                onChange={e => setPauseExisting(e.target.checked)}
              />
            }
            label={
              <Typography variant='caption' color='text.secondary'>
                Retroactively pause existing active links pointing to this domain or subdomains
              </Typography>
            }
            sx={{ m: 0 }}
          />

          {addMutation.isError && (
            <Alert severity='error' sx={{ mt: 1 }}>
              {(addMutation.error as Error)?.message || 'Failed to add domain to blocklist.'}
            </Alert>
          )}

          {actionSuccessMsg && (
            <Alert severity='success' onClose={() => setActionSuccessMsg(null)} sx={{ mt: 1 }}>
              {actionSuccessMsg}
            </Alert>
          )}
        </CardContent>
      </Card>

      {/* Blocked Domains Table */}
      <Box className='flex flex-col gap-3'>
        <Box className='flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between'>
          <Typography variant='subtitle2' fontWeight={700}>
            Enforced Blocklist ({data?.total || 0})
          </Typography>
          <TextField
            size='small'
            placeholder='Search domain or reason...'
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
            {(error as Error)?.message || 'Failed to load blocked domains.'}
          </Alert>
        )}

        <TableContainer
          sx={{
            display: { xs: 'none', md: 'block' },
            border: '1px solid',
            borderColor: 'divider',
            borderRadius: 2.5,
            bgcolor: 'background.paper'
          }}
        >
          <Table size='small'>
            <TableHead>
              <TableRow sx={{ bgcolor: 'action.hover' }}>
                <TableCell sx={{ fontWeight: 700, fontSize: 12 }}>Domain Pattern</TableCell>
                <TableCell sx={{ fontWeight: 700, fontSize: 12 }}>Reason</TableCell>
                <TableCell sx={{ fontWeight: 700, fontSize: 12 }}>Added Date</TableCell>
                <TableCell sx={{ fontWeight: 700, fontSize: 12, textAlign: 'right' }}>
                  Action
                </TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {isLoading ? (
                <TableRow>
                  <TableCell colSpan={4} align='center' sx={{ py: 6 }}>
                    <CircularProgress size={28} />
                  </TableCell>
                </TableRow>
              ) : !data?.items.length ? (
                <TableRow>
                  <TableCell colSpan={4} align='center' sx={{ py: 6 }}>
                    <Box className='flex flex-col items-center justify-center gap-1'>
                      <Icon icon='tabler:shield-check' width={32} className='text-emerald-500' />
                      <Typography variant='body2' fontWeight={600} color='text.primary'>
                        No blocked domains match your search
                      </Typography>
                    </Box>
                  </TableCell>
                </TableRow>
              ) : (
                data.items.map(b => (
                  <TableRow key={b.id} hover sx={{ '&:last-child td': { borderBottom: 0 } }}>
                    <TableCell>
                      <Typography
                        variant='body2'
                        fontWeight={700}
                        fontFamily='monospace'
                        color='error.main'
                      >
                        {b.domain}
                      </Typography>
                    </TableCell>
                    <TableCell>
                      <Typography variant='caption' color='text.secondary'>
                        {b.reason || 'No description provided'}
                      </Typography>
                    </TableCell>
                    <TableCell>
                      <Typography variant='caption' color='text.secondary'>
                        {formatDateTime(b.created_at)}
                      </Typography>
                    </TableCell>
                    <TableCell align='right'>
                      <Button
                        size='small'
                        variant='outlined'
                        color='error'
                        onClick={() => setSelectedToDelete(b)}
                        sx={{
                          fontSize: 11,
                          textTransform: 'none',
                          py: 0.25,
                          px: 1,
                          borderRadius: 1.5
                        }}
                      >
                        Unblock
                      </Button>
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </TableContainer>

        <Box sx={{ display: { xs: 'flex', md: 'none' } }} className='flex-col gap-2.5'>
          {isLoading ? (
            <Box className='flex justify-center py-6'>
              <CircularProgress size={26} />
            </Box>
          ) : !data?.items.length ? (
            <Box className='flex flex-col items-center justify-center gap-1 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] py-6 text-center'>
              <Icon icon='tabler:shield-check' width={32} className='text-emerald-500' />
              <Typography variant='body2' fontWeight={600} color='text.primary'>
                No blocked domains match your search
              </Typography>
            </Box>
          ) : (
            data.items.map(b => (
              <Box
                key={b.id}
                data-testid={`blocklist-card-${b.id}`}
                className='rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3.5'
              >
                <Typography
                  variant='body2'
                  fontWeight={700}
                  fontFamily='monospace'
                  color='error.main'
                  className='break-all'
                >
                  {b.domain}
                </Typography>
                <Typography variant='caption' color='text.secondary' display='block' className='mt-1'>
                  {b.reason || 'No description provided'}
                </Typography>
                <Box className='mt-2.5 flex items-center justify-between gap-2 border-t border-[var(--border-hairline)] pt-2'>
                  <Typography variant='caption' color='text.secondary'>
                    {formatDateTime(b.created_at)}
                  </Typography>
                  <Button
                    size='small'
                    variant='outlined'
                    color='error'
                    onClick={() => setSelectedToDelete(b)}
                    sx={{ fontSize: 11, textTransform: 'none', py: 0.25, px: 1.25, borderRadius: 1.5 }}
                  >
                    Unblock
                  </Button>
                </Box>
              </Box>
            ))
          )}
        </Box>
      </Box>

      {/* Delete Confirmation Modal */}
      <Dialog
        open={Boolean(selectedToDelete)}
        onClose={() => setSelectedToDelete(null)}
        maxWidth='xs'
        fullWidth
      >
        <DialogTitle sx={{ fontWeight: 700 }}>Unblock Domain?</DialogTitle>
        <DialogContent>
          <Typography variant='body2' color='text.secondary'>
            Are you sure you want to remove &quot;{selectedToDelete?.domain}&quot; from the
            blocklist? Users will once again be able to create short links redirecting to this
            domain.
          </Typography>
          {removeMutation.isError && (
            <Alert severity='error' sx={{ mt: 2 }}>
              {(removeMutation.error as Error)?.message || 'Failed to remove domain.'}
            </Alert>
          )}
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2.5 }}>
          <Button onClick={() => setSelectedToDelete(null)} color='inherit'>
            Cancel
          </Button>
          <Button
            variant='contained'
            color='error'
            onClick={handleConfirmDelete}
            disabled={removeMutation.isPending}
            startIcon={removeMutation.isPending ? <CircularProgress size={16} /> : null}
          >
            Confirm Unblock
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  )
}
