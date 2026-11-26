'use client'

import { useMemo, useState } from 'react'
import type { FormEvent } from 'react'

import Link from 'next/link'
import { useRouter } from 'next/navigation'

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
import { useAuth } from '@/hooks/useAuth'
import { evaluatePasswordStrength } from '@/utils/passwordStrength'
import EditorialAuthShell from '@components/auth/EditorialAuthShell'
import GoogleAuthButton from '@components/auth/GoogleAuthButton'
import { useToast } from '@core/hooks/useToast'

export default function RegisterView() {
  const router = useRouter()
  const { register } = useAuth()
  const { showToast } = useToast()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirm, setShowConfirm] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const strength = useMemo(() => evaluatePasswordStrength(password), [password])

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setErrorMsg(null)

    if (password.length < 10) {
      setErrorMsg('Password must be at least 10 characters long.')
      return
    }

    if (password !== confirmPassword) {
      setErrorMsg('Passwords do not match.')
      return
    }

    setSubmitting(true)
    try {
      await register({ email: email.trim(), password })
      showToast('Account created successfully.', 'success')
      router.push('/dashboard')
    } catch (err) {
      setErrorMsg(extractApiErrorMessage(err, 'Registration failed.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <EditorialAuthShell
      title='Create an Account'
      subtitle='Unlock branded custom aliases, expiration caps, and deep analytics.'
      footer={
        <span className='text-[var(--text-muted)]'>
          Already have an account?{' '}
          <Link
            href='/login'
            className='font-semibold text-[var(--accent-text)] no-underline hover:underline'
          >
            Sign in
          </Link>
        </span>
      }
    >
      <GoogleAuthButton mode='signup' />

      <form onSubmit={e => void handleSubmit(e)} className='flex flex-col gap-4'>
        <TextField
          required
          fullWidth
          type='email'
          label='Email Address'
          autoComplete='email'
          value={email}
          onChange={e => setEmail(e.target.value)}
        />
        <Box>
          <TextField
            required
            fullWidth
            type={showPassword ? 'text' : 'password'}
            label='Password (10+ characters)'
            autoComplete='new-password'
            value={password}
            onChange={e => setPassword(e.target.value)}
            helperText='Any combination of letters, numbers, spaces, and symbols'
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
          {password.length > 0 && (
            <Box className='mt-2' data-testid='password-strength-meter'>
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
          type={showConfirm ? 'text' : 'password'}
          label='Confirm Password'
          autoComplete='new-password'
          value={confirmPassword}
          onChange={e => setConfirmPassword(e.target.value)}
          InputProps={{
            endAdornment: (
              <InputAdornment position='end'>
                <IconButton
                  size='small'
                  aria-label='Toggle confirm password visibility'
                  onClick={() => setShowConfirm(prev => !prev)}
                  edge='end'
                >
                  <Icon icon={showConfirm ? 'tabler:eye-off' : 'tabler:eye'} width={18} />
                </IconButton>
              </InputAdornment>
            )
          }}
        />

        {errorMsg && <Alert severity='error'>{errorMsg}</Alert>}

        <Button
          type='submit'
          variant='contained'
          size='large'
          disabled={submitting}
          className='mt-2'
        >
          {submitting ? 'Creating account...' : 'Create Account'}
        </Button>
      </form>
    </EditorialAuthShell>
  )
}
