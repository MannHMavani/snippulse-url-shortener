'use client'

import { useState } from 'react'
import type { FormEvent } from 'react'

import { Icon } from '@iconify/react/offline'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import Checkbox from '@mui/material/Checkbox'
import Chip from '@mui/material/Chip'
import FormControlLabel from '@mui/material/FormControlLabel'
import FormGroup from '@mui/material/FormGroup'
import Grid from '@mui/material/Grid'
import IconButton from '@mui/material/IconButton'
import Table from '@mui/material/Table'
import TableBody from '@mui/material/TableBody'
import TableCell from '@mui/material/TableCell'
import TableContainer from '@mui/material/TableContainer'
import TableHead from '@mui/material/TableHead'
import TableRow from '@mui/material/TableRow'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'
import { useTheme } from '@mui/material/styles'
import useMediaQuery from '@mui/material/useMediaQuery'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { extractApiErrorMessage } from '@/api/api'
import {
  changePasswordAction,
  createApiKeyAction,
  listApiKeysAction,
  revokeApiKeyAction
} from '@/api-actions/authActions'
import { useAuth } from '@/hooks/useAuth'
import type { ApiKeyScope } from '@/types/authTypes'
import { formatDateTime } from '@/utils/formatters'
import { useToast } from '@core/hooks/useToast'

const AVAILABLE_SCOPES: Array<{ value: ApiKeyScope; label: string }> = [
  { value: 'links:read', label: 'Read Links' },
  { value: 'links:write', label: 'Create / Edit / Delete Links' },
  { value: 'analytics:read', label: 'Read Analytics' }
]

export default function AccountSettingsView() {
  const theme = useTheme()
  const isCompact = useMediaQuery(theme.breakpoints.down('md'))
  const queryClient = useQueryClient()
  const { user, refreshProfile } = useAuth()
  const { showToast } = useToast()

  const hasPassword = user?.has_password !== false

  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [pwError, setPwError] = useState<string | null>(null)
  const [pwBusy, setPwBusy] = useState(false)

  const [keyName, setKeyName] = useState('')
  const [selectedScopes, setSelectedScopes] = useState<ApiKeyScope[]>([
    'links:read',
    'links:write',
    'analytics:read'
  ])
  const [expiresDays, setExpiresDays] = useState('90')
  const [revealedKey, setRevealedKey] = useState<string | null>(null)

  const keysQuery = useQuery({
    queryKey: ['api-keys'],
    queryFn: listApiKeysAction
  })

  const createKeyMutation = useMutation({
    mutationFn: createApiKeyAction,
    onSuccess: async data => {
      setRevealedKey(data.raw_key)
      setKeyName('')
      await queryClient.invalidateQueries({ queryKey: ['api-keys'] })
      showToast('Scoped API key created.', 'success')
    }
  })

  const revokeKeyMutation = useMutation({
    mutationFn: revokeApiKeyAction,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['api-keys'] })
      showToast('API key revoked.', 'success')
    }
  })

  const handlePasswordSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setPwError(null)
    if (newPassword.length < 10) {
      setPwError('New password must be at least 10 characters long.')
      return
    }
    if (newPassword !== confirmPassword) {
      setPwError('Passwords do not match.')
      return
    }

    setPwBusy(true)
    try {
      const msg = await changePasswordAction(
        hasPassword
          ? { current_password: currentPassword, new_password: newPassword }
          : { new_password: newPassword }
      )
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
      await refreshProfile()
      showToast(msg, 'success')
    } catch (err) {
      setPwError(extractApiErrorMessage(err, 'Unable to change password.'))
    } finally {
      setPwBusy(false)
    }
  }

  const toggleScope = (scope: ApiKeyScope) => {
    setSelectedScopes(prev =>
      prev.includes(scope) ? prev.filter(s => s !== scope) : [...prev, scope]
    )
  }

  const handleCreateKey = async (e: FormEvent) => {
    e.preventDefault()
    if (!keyName.trim() || selectedScopes.length === 0) {
      showToast('Provide a key name and at least one scope.', 'warning')
      return
    }
    const parsedDays = expiresDays.trim() ? Number.parseInt(expiresDays, 10) : undefined
    try {
      await createKeyMutation.mutateAsync({
        name: keyName.trim(),
        scopes: selectedScopes,
        expires_in_days: parsedDays && parsedDays > 0 ? parsedDays : undefined
      })
    } catch (err) {
      showToast(extractApiErrorMessage(err, 'Failed to create API key.'), 'error')
    }
  }

  const copyRawKey = async () => {
    if (!revealedKey) return
    try {
      await navigator.clipboard.writeText(revealedKey)
      showToast('API key copied to clipboard.', 'success')
    } catch {
      showToast('Please copy the key manually.', 'warning')
    }
  }

  return (
    <Box className='flex flex-col gap-6'>
      <Box>
        <Typography variant='h4' fontWeight={800} className='editorial-serif' color='text.primary'>
          Security & API Keys
        </Typography>
        <Typography variant='body2' color='text.secondary'>
          Update your password and manage scoped developer API keys.
        </Typography>
      </Box>

      {/* Connected Sign-In Methods Summary */}
      <Card>
        <CardContent className='flex flex-col justify-between gap-3 p-5 sm:flex-row sm:items-center'>
          <Box>
            <Typography variant='subtitle1' fontWeight={700}>
              Connected Sign-In Methods
            </Typography>
            <Typography variant='body2' color='text.secondary'>
              {user?.full_name ? `${user.full_name} · ` : ''}
              {user?.email}
            </Typography>
          </Box>
          <Box className='flex flex-wrap items-center gap-2'>
            <Chip
              size='small'
              variant='outlined'
              color={user?.google_linked ? 'success' : 'default'}
              icon={<Icon icon={user?.google_linked ? 'tabler:brand-google' : 'tabler:mail'} width={15} />}
              label={user?.google_linked ? 'Google Linked' : 'Email Only'}
              sx={{ fontWeight: 600 }}
            />
            <Chip
              size='small'
              variant='outlined'
              color={hasPassword ? 'primary' : 'warning'}
              icon={<Icon icon='tabler:key' width={15} />}
              label={hasPassword ? 'Password Set' : 'No Password Set'}
              sx={{ fontWeight: 600 }}
            />
          </Box>
        </CardContent>
      </Card>

      <Grid container spacing={3}>
        <Grid item xs={12} md={5}>
          <Card>
            <CardContent className='p-5'>
              <Typography variant='subtitle1' fontWeight={700} className='mb-3'>
                {hasPassword ? 'Change Password' : 'Set Account Password'}
              </Typography>
              <form onSubmit={e => void handlePasswordSubmit(e)} className='flex flex-col gap-3'>
                {hasPassword && (
                  <TextField
                    required
                    fullWidth
                    type='password'
                    label='Current Password'
                    value={currentPassword}
                    onChange={e => setCurrentPassword(e.target.value)}
                  />
                )}
                <TextField
                  required
                  fullWidth
                  type='password'
                  label='New Password (10+ characters)'
                  value={newPassword}
                  onChange={e => setNewPassword(e.target.value)}
                />
                <TextField
                  required
                  fullWidth
                  type='password'
                  label='Confirm New Password'
                  value={confirmPassword}
                  onChange={e => setConfirmPassword(e.target.value)}
                />
                {pwError && <Alert severity='error'>{pwError}</Alert>}
                <Button type='submit' variant='contained' disabled={pwBusy}>
                  {pwBusy ? 'Updating...' : 'Update Password'}
                </Button>
              </form>
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} md={7}>
          <Card>
            <CardContent className='p-5'>
              <Typography variant='subtitle1' fontWeight={700} className='mb-3'>
                Create Scoped API Key
              </Typography>

              <form onSubmit={e => void handleCreateKey(e)} className='flex flex-col gap-3'>
                <Box className='grid grid-cols-1 gap-3 sm:grid-cols-2'>
                  <TextField
                    required
                    fullWidth
                    label='Key Name'
                    placeholder='CI Deploy Script'
                    value={keyName}
                    onChange={e => setKeyName(e.target.value)}
                  />
                  <TextField
                    fullWidth
                    type='number'
                    label='Expires in Days (optional)'
                    inputProps={{ min: 1, max: 365 }}
                    value={expiresDays}
                    onChange={e => setExpiresDays(e.target.value)}
                  />
                </Box>

                <FormGroup row>
                  {AVAILABLE_SCOPES.map(sc => (
                    <FormControlLabel
                      key={sc.value}
                      control={
                        <Checkbox
                          size='small'
                          checked={selectedScopes.includes(sc.value)}
                          onChange={() => toggleScope(sc.value)}
                        />
                      }
                      label={sc.label}
                    />
                  ))}
                </FormGroup>

                <Button
                  type='submit'
                  variant='contained'
                  disabled={createKeyMutation.isPending}
                  className='w-full sm:w-auto sm:self-start'
                >
                  {createKeyMutation.isPending ? 'Generating...' : 'Generate API Key'}
                </Button>
              </form>

              {revealedKey && (
                <Alert
                  severity='warning'
                  className='mt-4'
                  action={
                    <Button color='inherit' size='small' onClick={() => void copyRawKey()}>
                      Copy
                    </Button>
                  }
                >
                  <Typography variant='caption' display='block' fontWeight={700}>
                    Copy this key now—it will not be displayed again:
                  </Typography>
                  <code className='break-all font-mono text-xs'>{revealedKey}</code>
                </Alert>
              )}
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      <Card>
        <CardContent className='p-5'>
          <Typography variant='subtitle1' fontWeight={700} className='mb-3'>
            Active & Revoked API Keys
          </Typography>
          {!isCompact ? (
            <TableContainer>
              <Table size='small'>
                <TableHead>
                  <TableRow>
                    <TableCell>Name</TableCell>
                    <TableCell>Prefix</TableCell>
                    <TableCell>Scopes</TableCell>
                    <TableCell>Last Used</TableCell>
                    <TableCell>Status</TableCell>
                    <TableCell align='right'>Revoke</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {(keysQuery.data ?? []).length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={6} align='center'>
                        <Typography variant='body2' color='text.secondary'>
                          No API keys generated yet.
                        </Typography>
                      </TableCell>
                    </TableRow>
                  ) : (
                    keysQuery.data?.map(key => (
                      <TableRow key={key.id}>
                        <TableCell>{key.name}</TableCell>
                        <TableCell className='font-mono text-xs'>{key.key_prefix}…</TableCell>
                        <TableCell>
                          <Box className='flex flex-wrap gap-1'>
                            {key.scopes.map(s => (
                              <Chip key={s} label={s} size='small' variant='outlined' />
                            ))}
                          </Box>
                        </TableCell>
                        <TableCell>{formatDateTime(key.last_used_at)}</TableCell>
                        <TableCell>
                          <Chip
                            label={key.revoked ? 'Revoked' : 'Active'}
                            color={key.revoked ? 'default' : 'success'}
                            size='small'
                          />
                        </TableCell>
                        <TableCell align='right'>
                          <IconButton
                            size='small'
                            color='error'
                            disabled={key.revoked || revokeKeyMutation.isPending}
                            onClick={() => void revokeKeyMutation.mutateAsync(key.id)}
                          >
                            <Icon icon='tabler:trash' width={18} />
                          </IconButton>
                        </TableCell>
                      </TableRow>
                    ))
                  )}
                </TableBody>
              </Table>
            </TableContainer>
          ) : (
            <Box className='flex flex-col gap-3'>
            {(keysQuery.data ?? []).length === 0 ? (
              <Typography variant='body2' color='text.secondary' className='py-4 text-center'>
                No API keys generated yet.
              </Typography>
            ) : (
              keysQuery.data?.map(key => (
                <Box
                  key={key.id}
                  data-testid={`api-key-card-${key.id}`}
                  className='rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3.5'
                >
                  <Box className='flex items-start justify-between gap-2'>
                    <Box className='min-w-0'>
                      <Typography variant='body2' fontWeight={700} noWrap>
                        {key.name}
                      </Typography>
                      <Typography variant='caption' color='text.secondary' className='font-mono'>
                        {key.key_prefix}…
                      </Typography>
                    </Box>
                    <Chip
                      label={key.revoked ? 'Revoked' : 'Active'}
                      color={key.revoked ? 'default' : 'success'}
                      size='small'
                    />
                  </Box>

                  <Box className='mt-2 flex flex-wrap gap-1'>
                    {key.scopes.map(s => (
                      <Chip key={s} label={s} size='small' variant='outlined' />
                    ))}
                  </Box>

                  <Box className='mt-3 flex items-center justify-between gap-2 border-t border-[var(--border-hairline)] pt-2'>
                    <Typography variant='caption' color='text.secondary'>
                      Last used: {formatDateTime(key.last_used_at)}
                    </Typography>
                    <Button
                      size='small'
                      color='error'
                      variant='text'
                      disabled={key.revoked || revokeKeyMutation.isPending}
                      onClick={() => void revokeKeyMutation.mutateAsync(key.id)}
                      startIcon={<Icon icon='tabler:trash' width={16} />}
                    >
                      Revoke
                    </Button>
                  </Box>
                </Box>
              ))
            )}
            </Box>
          )}
        </CardContent>
      </Card>
    </Box>
  )
}
