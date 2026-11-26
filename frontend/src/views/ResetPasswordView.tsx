'use client'

import { useMemo, useState } from 'react'
import type { FormEvent } from 'react'

import Link from 'next/link'
import { useRouter, useSearchParams } from 'next/navigation'

import { Icon } from '@iconify/react/offline'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import IconButton from '@mui/material/IconButton'
import InputAdornment from '@mui/material/InputAdornment'
import LinearProgress from '@mui/material/LinearProgress'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'

import { extractApiErrorMessage } from '@/api/api'
import { resetPasswordAction } from '@/api-actions/authActions'
import { evaluatePasswordStrength } from '@/utils/passwordStrength'
import EditorialAuthShell from '@components/auth/EditorialAuthShell'
import { useToast } from '@core/hooks/useToast'

export default function ResetPasswordView() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const { showToast } = useToast()

  const [token, setToken] = useState(searchParams.get('token') || '')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const strength = useMemo(() => evaluatePasswordStrength(newPassword), [newPassword])

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setErrorMsg(null)

    if (newPassword.length < 10) {
      setErrorMsg('Password must be at least 10 characters long.')
      return
    }
    if (newPassword !== confirmPassword) {
      setErrorMsg('Passwords do not match.')
      return
    }

    setSubmitting(true)
    try {
      const msg = await resetPasswordAction({ token: token.trim(), new_password: newPassword })
      showToast(msg, 'success')
      router.push('/login')
    } catch (err) {
      setErrorMsg(extractApiErrorMessage(err, 'Password reset failed.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <EditorialAuthShell
      title='Choose a New Password'
      subtitle='Set a strong new password of at least 10 characters for your account.'
      footer={
        <Link
          href='/login'
          className='font-semibold text-[var(--accent-text)] no-underline hover:underline'
        >
          Return to Sign In
        </Link>
      }
    >
      <form onSubmit={e => void handleSubmit(e)} className='flex flex-col gap-4'>
        <TextField
          required
          fullWidth
          label='Reset Token'
          value={token}
          onChange={e => setToken(e.target.value)}
        />
        <Box>
          <TextField
            required
            fullWidth
            type={showPassword ? 'text' : 'password'}
            label='New Password (10+ characters)'
            value={newPassword}
            onChange={e => setNewPassword(e.target.value)}
            InputProps={{
              endAdornment: (
                <InputAdornment position='end'>
                  <IconButton
                    size='small'
                    aria-label='Toggle password visibility'
                    onClick={() => setShowPassword(prev => !prev)}
                    edge='end'
                  >
                    <Icon icon={showPassword ? 'tabler:eye-off' : 'tabler:eye'} width={18} />
                  </IconButton>
                </InputAdornment>
              )
            }}
          />
          {newPassword.length > 0 && (
            <Box className='mt-2'>
              <Box className='mb-1 flex items-center justify-between'>
                <Typography variant='caption' color='text.secondary'>
                  Password strength
                </Typography>
                <Typography variant='caption' fontWeight={700} color={`${strength.color}.main`}>
                  {strength.label}
                </Typography>
              </Box>
              <LinearProgress
                variant='determinate'
                value={strength.percent}
                color={strength.color}
                sx={{ height: 5, borderRadius: 4 }}
              />
            </Box>
          )}
        </Box>
        <TextField
          required
          fullWidth
          type={showPassword ? 'text' : 'password'}
          label='Confirm New Password'
          value={confirmPassword}
          onChange={e => setConfirmPassword(e.target.value)}
        />
        {errorMsg && <Alert severity='error'>{errorMsg}</Alert>}
        <Button type='submit' variant='contained' size='large' disabled={submitting}>
          {submitting ? 'Updating...' : 'Update Password'}
        </Button>
      </form>
    </EditorialAuthShell>
  )
}
