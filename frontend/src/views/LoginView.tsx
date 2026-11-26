'use client'

import { useState } from 'react'
import type { FormEvent } from 'react'

import Link from 'next/link'
import { useRouter, useSearchParams } from 'next/navigation'

import { Icon } from '@iconify/react/offline'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import IconButton from '@mui/material/IconButton'
import InputAdornment from '@mui/material/InputAdornment'
import TextField from '@mui/material/TextField'

import { extractApiErrorMessage } from '@/api/api'
import { useAuth } from '@/hooks/useAuth'
import EditorialAuthShell from '@components/auth/EditorialAuthShell'
import GoogleAuthButton, { mapGoogleOAuthError } from '@components/auth/GoogleAuthButton'
import { useToast } from '@core/hooks/useToast'

export default function LoginView() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const { login } = useAuth()
  const { showToast } = useToast()

  const nextParam = searchParams.get('next')
  const safeNext =
    nextParam && nextParam.startsWith('/') && !nextParam.startsWith('//') ? nextParam : '/dashboard'
  const oauthError = mapGoogleOAuthError(searchParams.get('error'))

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setErrorMsg(null)
    setSubmitting(true)

    try {
      await login({ email: email.trim(), password })
      showToast('Signed in successfully.', 'success')
      router.push(safeNext)
    } catch (err) {
      setErrorMsg(extractApiErrorMessage(err, 'Sign in failed.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <EditorialAuthShell
      title='Welcome Back'
      subtitle='Sign in to manage your short links, QR codes, and real-time analytics.'
      footer={
        <Box className='flex flex-col gap-2 text-[var(--text-muted)]'>
          <Link
            href='/forgot-password'
            className='font-medium text-inherit no-underline hover:underline'
          >
            Forgot your password?
          </Link>
          <div>
            Don’t have an account?{' '}
            <Link
              href='/register'
              className='font-semibold text-[var(--accent-text)] no-underline hover:underline'
            >
              Create one
            </Link>
          </div>
        </Box>
      }
    >
      <GoogleAuthButton nextPath={safeNext} mode='signin' />

      <form onSubmit={e => void handleSubmit(e)} className='flex flex-col gap-4'>
        {oauthError && !errorMsg && <Alert severity='warning'>{oauthError}</Alert>}
        <TextField
          required
          fullWidth
          type='email'
          label='Email Address'
          autoComplete='email'
          value={email}
          onChange={e => setEmail(e.target.value)}
        />
        <TextField
          required
          fullWidth
          type={showPassword ? 'text' : 'password'}
          label='Password'
          autoComplete='current-password'
          value={password}
          onChange={e => setPassword(e.target.value)}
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

        {errorMsg && <Alert severity='error'>{errorMsg}</Alert>}

        <Button
          type='submit'
          variant='contained'
          size='large'
          disabled={submitting}
          className='mt-2'
        >
          {submitting ? 'Signing in...' : 'Sign In'}
        </Button>
      </form>
    </EditorialAuthShell>
  )
}
