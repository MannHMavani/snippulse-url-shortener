'use client'

import { useState } from 'react'
import type { FormEvent } from 'react'

import Link from 'next/link'

import { Icon } from '@iconify/react/offline'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import FormControl from '@mui/material/FormControl'
import InputLabel from '@mui/material/InputLabel'
import MenuItem from '@mui/material/MenuItem'
import Select from '@mui/material/Select'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'

import { extractApiErrorMessage } from '@/api/api'
import { submitAbuseReportAction } from '@/api-actions/linkActions'
import { useAuth } from '@/hooks/useAuth'
import Footer from '@components/layout/Footer'
import Navbar from '@components/layout/Navbar'
import BlankLayout from '@layouts/BlankLayout'
import VerticalLayout from '@layouts/VerticalLayout'
import type { AbuseReportPayload } from '@menu/components/links/types/linkTypes'

export default function ReportAbuseView() {
  const { isAuthenticated } = useAuth()
  const [shortCode, setShortCode] = useState('')
  const [reason, setReason] = useState<AbuseReportPayload['reason']>('phishing')
  const [details, setDetails] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [submittedMsg, setSubmittedMsg] = useState<string | null>(null)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setErrorMsg(null)
    setSubmittedMsg(null)

    const cleanedCode = shortCode.trim().replace(/^.*\/+/, '')
    if (!cleanedCode) {
      setErrorMsg('Please enter the short code or short URL.')
      return
    }

    setSubmitting(true)
    try {
      const msg = await submitAbuseReportAction({
        short_code: cleanedCode,
        reason,
        details: details.trim() || undefined
      })
      setSubmittedMsg(msg)
      setShortCode('')
      setDetails('')
    } catch (err) {
      setErrorMsg(extractApiErrorMessage(err, 'Unable to submit report.'))
    } finally {
      setSubmitting(false)
    }
  }

  const card = (
    <Box
      className={
        isAuthenticated
          ? 'flex w-full items-center justify-center py-2'
          : 'flex w-full items-center justify-center py-8'
      }
    >
      <Card className='w-full max-w-lg'>
        <CardContent className='p-6 sm:p-8'>
          <Box className='mb-6 text-center'>
            <Box
              className='mx-auto flex h-12 w-12 items-center justify-center rounded-2xl'
              sx={{
                bgcolor: theme =>
                  theme.palette.mode === 'dark' ? 'rgba(225, 29, 72, 0.16)' : '#FFF1F2',
                color: theme => (theme.palette.mode === 'dark' ? '#FDA4AF' : '#E11D48')
              }}
            >
              <Icon icon='tabler:flag' width={26} />
            </Box>
            <Typography variant='h5' fontWeight={800} className='editorial-serif mt-3'>
              Report Abusive Link
            </Typography>
            <Typography variant='body2' color='text.secondary'>
              Help keep SnipPulse safe by reporting phishing, malware, or spam destinations.
            </Typography>
          </Box>

          <form onSubmit={e => void handleSubmit(e)} className='flex flex-col gap-4'>
            <TextField
              required
              fullWidth
              label='Short Code or Short URL'
              placeholder='abc1234'
              value={shortCode}
              onChange={e => setShortCode(e.target.value)}
            />
            <FormControl fullWidth size='small'>
              <InputLabel id='abuse-reason-label'>Reason</InputLabel>
              <Select
                labelId='abuse-reason-label'
                label='Reason'
                value={reason}
                onChange={e => setReason(e.target.value as AbuseReportPayload['reason'])}
              >
                <MenuItem value='phishing'>Phishing / Credential Theft</MenuItem>
                <MenuItem value='malware'>Malware / Unwanted Software</MenuItem>
                <MenuItem value='spam'>Spam / Scams</MenuItem>
                <MenuItem value='illegal'>Illegal Content</MenuItem>
                <MenuItem value='other'>Other</MenuItem>
              </Select>
            </FormControl>
            <TextField
              fullWidth
              multiline
              minRows={3}
              label='Additional Details (optional)'
              value={details}
              onChange={e => setDetails(e.target.value)}
            />
            {errorMsg && <Alert severity='error'>{errorMsg}</Alert>}
            {submittedMsg && <Alert severity='success'>{submittedMsg}</Alert>}
            <Button type='submit' variant='contained' color='error' size='large' disabled={submitting}>
              {submitting ? 'Submitting...' : 'Submit Report'}
            </Button>
          </form>

          <Box className='mt-5 text-center text-sm'>
            <Link
              href={isAuthenticated ? '/dashboard' : '/'}
              className='font-semibold text-[var(--accent-text)] no-underline hover:underline'
            >
              {isAuthenticated ? 'Return to Dashboard' : 'Return to Homepage'}
            </Link>
          </Box>
        </CardContent>
      </Card>
    </Box>
  )

  if (isAuthenticated) {
    return <VerticalLayout>{card}</VerticalLayout>
  }

  return (
    <BlankLayout>
      <Box className='flex min-h-screen flex-col'>
        <Navbar showBrand />
        <Box className='flex flex-1 items-center justify-center p-4'>{card}</Box>
        <Footer />
      </Box>
    </BlankLayout>
  )
}
