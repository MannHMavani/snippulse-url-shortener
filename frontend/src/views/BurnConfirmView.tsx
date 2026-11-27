'use client'

import { useEffect, useState } from 'react'

import Link from 'next/link'
import { useRouter, useSearchParams } from 'next/navigation'

import { Icon } from '@iconify/react/offline'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import CircularProgress from '@mui/material/CircularProgress'
import Typography from '@mui/material/Typography'

import ThemeSwitcher from '@components/layout/ThemeSwitcher'
import { consumeBurnLinkAction, getGateInfoAction } from '@/api-actions/linkActions'
import type { GateInfoResult } from '@menu/components/links/types/linkTypes'
import { isSafeHttpUrl } from '@/utils/urlUtils'

const SAFE_SHORT_CODE = /^[a-zA-Z0-9_-]{1,64}$/

export default function BurnConfirmView() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const rawCode = searchParams.get('code') || ''
  const sParam = searchParams.get('s') || ''
  const safeCode = rawCode && SAFE_SHORT_CODE.test(rawCode) ? rawCode : null

  const [loadingGate, setLoadingGate] = useState(true)
  const [gateInfo, setGateInfo] = useState<GateInfoResult | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  useEffect(() => {
    if (!safeCode) {
      setLoadingGate(false)
      return
    }

    let isMounted = true
    getGateInfoAction(safeCode)
      .then(info => {
        if (!isMounted) return
        setGateInfo(info)
        setLoadingGate(false)
      })
      .catch((err: any) => {
        if (!isMounted) return
        setLoadingGate(false)
        const status = err?.response?.status
        const reason = err?.response?.data?.data?.reason || (status === 410 ? 'expired' : 'not_found')
        router.replace(`/link-unavailable?reason=${encodeURIComponent(reason)}&code=${encodeURIComponent(safeCode)}`)
      })

    return () => {
      isMounted = false
    }
  }, [safeCode, router])

  const handleContinue = async () => {
    if (!safeCode || submitting) return

    setSubmitting(true)
    setErrorMsg(null)

    try {
      const source = sParam === 'qr' ? 'qr' : 'direct'
      const res = await consumeBurnLinkAction(safeCode, { source })

      if (res?.redirect_url && isSafeHttpUrl(res.redirect_url)) {
        window.location.assign(res.redirect_url)
      } else {
        setErrorMsg('Invalid redirect destination received.')
        setSubmitting(false)
      }
    } catch (err: any) {
      setSubmitting(false)
      const data = err?.response?.data
      if (err?.response?.status === 410) {
        router.replace(`/link-unavailable?reason=limit_reached&code=${encodeURIComponent(safeCode)}`)
      } else {
        setErrorMsg(data?.message || 'Failed to consume one-time link. Please try again.')
      }
    }
  }

  if (!safeCode) {
    return (
      <Box className='relative flex min-h-screen items-center justify-center px-4 pt-16 pb-6 sm:p-6 bg-[var(--background-default)]'>
        <Box className='absolute top-6 right-6'>
          <ThemeSwitcher />
        </Box>
        <Card className='w-full max-w-md p-6 text-center border border-[var(--border-subtle)] shadow-xl'>
          <Typography variant='h5' className='font-bold mb-2'>
            Link Not Found
          </Typography>
          <Typography variant='body2' className='text-[var(--text-secondary)] mb-6'>
            No valid link code was provided to view.
          </Typography>
          <Button component={Link} href='/' variant='contained' color='primary'>
            Return Home
          </Button>
        </Card>
      </Box>
    )
  }

  return (
    <Box className='relative flex min-h-screen items-center justify-center px-4 pt-16 pb-6 sm:p-4 bg-[var(--background-default)]'>
      <Box className='absolute top-4 right-4 sm:top-6 sm:right-6'>
        <ThemeSwitcher />
      </Box>

      <Card className='w-full max-w-md border border-[var(--border-subtle)] bg-[var(--background-paper)] shadow-2xl rounded-2xl overflow-hidden'>
        <Box className='h-2 bg-gradient-to-r from-amber-500 via-orange-500 to-rose-500' />
        <CardContent className='p-5 sm:p-8 flex flex-col items-center text-center'>
          {loadingGate ? (
            <Box className='py-12 flex flex-col items-center gap-4'>
              <CircularProgress size={40} />
              <Typography variant='body2' className='text-[var(--text-secondary)]'>
                Loading one-time link information...
              </Typography>
            </Box>
          ) : (
            <>
              <Box className='w-16 h-16 rounded-full flex items-center justify-center mb-5 bg-[var(--badge-rose-bg)] text-[var(--badge-rose-fg)] shadow-inner'>
                <Icon icon='tabler:flame' className='w-8 h-8' />
              </Box>

              <Typography variant='h5' className='font-bold text-[var(--text-primary)] mb-1'>
                {gateInfo?.title || 'One-Time / Burn Link'}
              </Typography>

              <Box className='inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-mono font-medium mb-6 bg-[var(--background-subtle)] text-[var(--text-secondary)] border border-[var(--border-subtle)]'>
                <Icon icon='tabler:link' className='w-3.5 h-3.5' />
                <span>/{safeCode}</span>
                {sParam === 'qr' && (
                  <span className='ml-1 px-1.5 py-0.2 rounded bg-orange-500/10 text-orange-500 text-[10px] font-bold'>
                    QR
                  </span>
                )}
              </Box>

              <Alert severity='warning' className='w-full mb-6 text-left text-xs'>
                <strong>Self-destruct notice:</strong> This link can only be viewed once. As soon as you continue, it will permanently close and cannot be opened again.
              </Alert>

              {errorMsg && (
                <Alert severity='error' className='w-full mb-5 text-left text-xs'>
                  {errorMsg}
                </Alert>
              )}

              <Button
                variant='contained'
                color='warning'
                size='large'
                onClick={handleContinue}
                disabled={submitting}
                className='w-full h-12 font-semibold shadow-md gap-2'
              >
                {submitting ? (
                  <>
                    <CircularProgress size={20} color='inherit' />
                    <span>Opening link...</span>
                  </>
                ) : (
                  <>
                    <span>View Link Now</span>
                    <Icon icon='tabler:arrow-right' className='w-5 h-5' />
                  </>
                )}
              </Button>

              <Box className='mt-8 pt-6 w-full border-t border-[var(--border-subtle)] flex items-center justify-between text-xs text-[var(--text-secondary)]'>
                <Box className='flex items-center gap-1'>
                  <Icon icon='tabler:shield-check' className='text-amber-500 w-4 h-4' />
                  <span>Crawler-Safe Burn Link</span>
                </Box>
                <Link href='/' className='hover:underline text-[var(--text-secondary)]'>
                  SnipPulse
                </Link>
              </Box>
            </>
          )}
        </CardContent>
      </Card>
    </Box>
  )
}
