'use client'

import { useState } from 'react'
import type { FormEvent } from 'react'

import Link from 'next/link'

import Alert from '@mui/material/Alert'
import Button from '@mui/material/Button'
import TextField from '@mui/material/TextField'

import { extractApiErrorMessage } from '@/api/api'
import { forgotPasswordAction } from '@/api-actions/authActions'
import EditorialAuthShell from '@components/auth/EditorialAuthShell'

export default function ForgotPasswordView() {
  const [email, setEmail] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [sentMessage, setSentMessage] = useState<string | null>(null)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setErrorMsg(null)
    setSentMessage(null)
    setSubmitting(true)
    try {
      const msg = await forgotPasswordAction({ email: email.trim() })
      setSentMessage(msg)
    } catch (err) {
      setErrorMsg(extractApiErrorMessage(err, 'Unable to process request.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <EditorialAuthShell
      title='Reset Password'
      subtitle='Enter your email address to receive single-use reset instructions.'
      footer={
        <Link
          href='/login'
          className='font-semibold text-[var(--accent-text)] no-underline hover:underline'
        >
          Back to Sign In
        </Link>
      }
    >
      <form onSubmit={e => void handleSubmit(e)} className='flex flex-col gap-4'>
        <TextField
          required
          fullWidth
          type='email'
          label='Email Address'
          value={email}
          onChange={e => setEmail(e.target.value)}
        />
        {errorMsg && <Alert severity='error'>{errorMsg}</Alert>}
        {sentMessage && <Alert severity='success'>{sentMessage}</Alert>}
        <Button type='submit' variant='contained' size='large' disabled={submitting}>
          {submitting ? 'Sending...' : 'Send Reset Link'}
        </Button>
      </form>
    </EditorialAuthShell>
  )
}
