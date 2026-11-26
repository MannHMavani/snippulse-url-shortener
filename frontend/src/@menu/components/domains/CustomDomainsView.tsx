'use client'

import { useState } from 'react'

import { Icon } from '@iconify/react/offline'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import Chip from '@mui/material/Chip'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogTitle from '@mui/material/DialogTitle'
import IconButton from '@mui/material/IconButton'
import Skeleton from '@mui/material/Skeleton'
import Switch from '@mui/material/Switch'
import Table from '@mui/material/Table'
import TableBody from '@mui/material/TableBody'
import TableCell from '@mui/material/TableCell'
import TableContainer from '@mui/material/TableContainer'
import TableHead from '@mui/material/TableHead'
import TableRow from '@mui/material/TableRow'
import Tooltip from '@mui/material/Tooltip'
import Typography from '@mui/material/Typography'

import { extractApiErrorMessage } from '@/api/api'
import { formatDateTime } from '@/utils/formatters'
import { useToast } from '@core/hooks/useToast'
import AddDomainDialog from '@menu/components/domains/components/AddDomainDialog'
import DnsInstructionsDialog from '@menu/components/domains/components/DnsInstructionsDialog'
import EditDomainDialog from '@menu/components/domains/components/EditDomainDialog'
import {
  useCustomDomainMutations,
  useCustomDomainsList
} from '@menu/components/domains/hooks/useCustomDomains'
import type { CustomDomainItem } from '@menu/components/domains/types/domainTypes'

export default function CustomDomainsView() {
  const { showToast } = useToast()
  const { data: domains, isLoading, isError, error } = useCustomDomainsList()
  const { updateMutation, deleteMutation } = useCustomDomainMutations()

  const [addOpen, setAddOpen] = useState(false)
  const [dnsTarget, setDnsTarget] = useState<CustomDomainItem | null>(null)
  const [editTarget, setEditTarget] = useState<CustomDomainItem | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<CustomDomainItem | null>(null)

  const handleToggleActive = async (domain: CustomDomainItem) => {
    try {
      await updateMutation.mutateAsync({
        domainId: domain.id,
        payload: { is_active: !domain.is_active }
      })
      showToast(
        domain.is_active ? `Domain ${domain.domain} paused.` : `Domain ${domain.domain} resumed.`,
        'success'
      )
    } catch (err) {
      showToast(extractApiErrorMessage(err, 'Failed to update domain status.'), 'error')
    }
  }

  const handleDelete = async () => {
    if (!deleteTarget) return
    try {
      const res = await deleteMutation.mutateAsync(deleteTarget.id)
      showToast(
        `Domain ${deleteTarget.domain} deleted (${res.archived_links_count} attached links archived).`,
        'success'
      )
      setDeleteTarget(null)
    } catch (err) {
      showToast(extractApiErrorMessage(err, 'Failed to delete domain.'), 'error')
    }
  }

  return (
    <Box className='flex flex-col gap-6'>
      {/* Header */}
      <Box className='flex flex-col justify-between gap-3 sm:flex-row sm:items-center'>
        <Box>
          <Typography variant='h4' fontWeight={800} className='editorial-serif' color='text.primary'>
            Custom Domains & Branded Links
          </Typography>
          <Typography variant='body2' color='text.secondary' className='mt-1 max-w-2xl'>
            Connect your own domain or subdomain (e.g. <code>go.brand.com</code>) to shorten links
            under your own brand identity. Each domain has its own independent namespace.
          </Typography>
        </Box>
        <Button
          variant='contained'
          color='primary'
          startIcon={<Icon icon='tabler:plus' width={18} />}
          onClick={() => setAddOpen(true)}
          className='self-start sm:self-auto'
        >
          Add Domain
        </Button>
      </Box>

      {/* Main Card */}
      <Card className='rounded-2xl border border-[var(--border-subtle)] shadow-sm'>
        <CardContent className='p-0'>
          <TableContainer>
            <Table size='medium'>
              <TableHead>
                <TableRow>
                  <TableCell>Domain</TableCell>
                  <TableCell align='center'>Status</TableCell>
                  <TableCell align='center'>Routing</TableCell>
                  <TableCell align='center'>Attached Links</TableCell>
                  <TableCell>Fallbacks</TableCell>
                  <TableCell>Added</TableCell>
                  <TableCell align='right'>Actions</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {isLoading ? (
                  Array.from({ length: 3 }).map((_, i) => (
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
                        {extractApiErrorMessage(error, 'Error loading custom domains.')}
                      </Typography>
                    </TableCell>
                  </TableRow>
                ) : !domains || domains.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={7} align='center' sx={{ py: 8 }}>
                      <Box className='flex flex-col items-center gap-3'>
                        <Box className='flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--surface-bg)] text-[var(--accent-text)]'>
                          <Icon icon='tabler:world-www' width={28} />
                        </Box>
                        <Typography variant='h6' fontWeight={700}>
                          No custom domains yet
                        </Typography>
                        <Typography variant='body2' color='text.secondary' className='max-w-md text-center'>
                          Build trust with custom branded links like <code>go.yourbrand.com/launch</code>.
                          Click below to configure your first domain.
                        </Typography>
                        <Button
                          variant='outlined'
                          color='primary'
                          startIcon={<Icon icon='tabler:plus' width={16} />}
                          onClick={() => setAddOpen(true)}
                        >
                          Add Your Domain
                        </Button>
                      </Box>
                    </TableCell>
                  </TableRow>
                ) : (
                  domains.map(d => (
                    <TableRow key={d.id} hover>
                      <TableCell>
                        <Box className='flex items-center gap-2'>
                          <Icon icon='tabler:world' width={18} className='text-stone-400' />
                          <Typography variant='body2' fontWeight={700} className='font-mono'>
                            {d.domain}
                          </Typography>
                        </Box>
                      </TableCell>

                      <TableCell align='center'>
                        {d.is_verified ? (
                          <Chip
                            size='small'
                            label='Verified'
                            color='success'
                            icon={<Icon icon='tabler:check' width={14} />}
                            variant='outlined'
                          />
                        ) : (
                          <Chip
                            size='small'
                            label='Pending DNS'
                            color='warning'
                            icon={<Icon icon='tabler:clock' width={14} />}
                            variant='outlined'
                            onClick={() => setDnsTarget(d)}
                            sx={{ cursor: 'pointer' }}
                          />
                        )}
                      </TableCell>

                      <TableCell align='center'>
                        <Tooltip title={d.is_active ? 'Active — links resolve' : 'Paused — links return 404'}>
                          <Switch
                            size='small'
                            checked={d.is_active}
                            onChange={() => void handleToggleActive(d)}
                            disabled={updateMutation.isPending}
                          />
                        </Tooltip>
                      </TableCell>

                      <TableCell align='center'>
                        <Typography variant='body2' fontWeight={600} className='tabular-nums'>
                          {d.links_count}
                        </Typography>
                      </TableCell>

                      <TableCell>
                        <Box className='flex flex-col text-xs'>
                          {d.root_redirect_url ? (
                            <span className='truncate text-stone-600 dark:text-stone-300' title={`Root /: ${d.root_redirect_url}`}>
                              / → {d.root_redirect_url}
                            </span>
                          ) : (
                            <span className='text-stone-400'>Root /: 404</span>
                          )}
                          {d.custom_404_url ? (
                            <span className='truncate text-stone-600 dark:text-stone-300' title={`404: ${d.custom_404_url}`}>
                              404 → {d.custom_404_url}
                            </span>
                          ) : null}
                        </Box>
                      </TableCell>

                      <TableCell>
                        <Typography variant='caption' color='text.secondary'>
                          {formatDateTime(d.created_at)}
                        </Typography>
                      </TableCell>

                      <TableCell align='right'>
                        <Box className='flex items-center justify-end gap-1'>
                          <Tooltip title='DNS Instructions & Verification'>
                            <IconButton
                              size='small'
                              aria-label='DNS Instructions & Verification'
                              onClick={() => setDnsTarget(d)}
                            >
                              <Icon icon='tabler:shield-cog' width={16} />
                            </IconButton>
                          </Tooltip>
                          <Tooltip title='Configure Fallbacks & Settings'>
                            <IconButton
                              size='small'
                              aria-label='Configure Fallbacks & Settings'
                              onClick={() => setEditTarget(d)}
                            >
                              <Icon icon='tabler:edit' width={16} />
                            </IconButton>
                          </Tooltip>
                          <Tooltip title='Delete Domain'>
                            <IconButton
                              size='small'
                              color='error'
                              aria-label='Delete Domain'
                              onClick={() => setDeleteTarget(d)}
                            >
                              <Icon icon='tabler:trash' width={16} />
                            </IconButton>
                          </Tooltip>
                        </Box>
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </TableContainer>
        </CardContent>
      </Card>

      {/* Dialogs */}
      <AddDomainDialog
        open={addOpen}
        onClose={() => setAddOpen(false)}
        onSuccess={newDomain => {
          setDnsTarget(newDomain)
        }}
      />

      <DnsInstructionsDialog
        open={Boolean(dnsTarget)}
        domain={dnsTarget}
        onClose={() => setDnsTarget(null)}
      />

      <EditDomainDialog
        open={Boolean(editTarget)}
        domain={editTarget}
        onClose={() => setEditTarget(null)}
      />

      {/* Delete Confirmation Dialog */}
      <Dialog open={Boolean(deleteTarget)} onClose={() => setDeleteTarget(null)} maxWidth='xs' fullWidth>
        <DialogTitle className='font-bold text-red-600 flex items-center gap-2'>
          <Icon icon='tabler:alert-triangle' width={20} />
          Delete Custom Domain?
        </DialogTitle>
        <DialogContent className='pt-2'>
          <Typography variant='body2' color='text.secondary'>
            Are you sure you want to delete <strong>{deleteTarget?.domain}</strong>?
          </Typography>
          <Alert severity='warning' className='mt-3 text-xs'>
            All {deleteTarget?.links_count ?? 0} short links under this domain will be archived and will
            no longer resolve. They will NOT be transferred to the default domain.
          </Alert>
        </DialogContent>
        <DialogActions className='px-6 pb-4'>
          <Button onClick={() => setDeleteTarget(null)} disabled={deleteMutation.isPending} color='inherit'>
            Cancel
          </Button>
          <Button
            variant='contained'
            color='error'
            onClick={() => void handleDelete()}
            disabled={deleteMutation.isPending}
          >
            {deleteMutation.isPending ? 'Deleting...' : 'Delete Domain'}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  )
}
