'use client'

import { useState } from 'react'

import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Divider from '@mui/material/Divider'
import Typography from '@mui/material/Typography'
import { useQuery } from '@tanstack/react-query'

import { fetchAuthProvidersAction, getGoogleAuthStartUrl } from '@/api-actions/authActions'

interface GoogleAuthButtonProps {
  nextPath?: string
  mode?: 'signin' | 'signup'
  layout?: 'block' | 'inline'
  size?: 'small' | 'medium' | 'large'
  label?: string
  testId?: string
}

const GOOGLE_ERROR_MESSAGES: Record<string, string> = {
  google_cancelled: 'Google sign-in was cancelled. You can try again or sign in with email.',
  google_state_invalid: 'Google sign-in session expired. Please try again.',
  google_unverified: 'Your Google account email must be verified to sign in.',
  google_conflict: 'This email is already linked to another Google account.',
  google_inactive: 'This account has been deactivated. Contact support for help.',
  google_not_configured: 'Google Sign-In is not currently configured on this server.',
  google_failed: 'Unable to complete Google Sign-In. Please try again.'
}

export function mapGoogleOAuthError(code: string | null): string | null {
  if (!code) return null
  return GOOGLE_ERROR_MESSAGES[code] ?? null
}

export function GoogleLogo({ size = 18 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox='0 0 24 24' aria-hidden='true'>
      <path
        fill='#4285F4'
        d='M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z'
      />
      <path
        fill='#34A853'
        d='M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z'
      />
      <path
        fill='#FBBC05'
        d='M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z'
      />
      <path
        fill='#EA4335'
        d='M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z'
      />
    </svg>
  )
}

export default function GoogleAuthButton({
  nextPath,
  mode = 'signin',
  layout = 'block',
  size = 'large',
  label: customLabel,
  testId = 'google-oauth-button'
}: GoogleAuthButtonProps) {
  const [redirecting, setRedirecting] = useState(false)

  const { data: providers } = useQuery({
    queryKey: ['auth-providers'],
    queryFn: fetchAuthProvidersAction,
    staleTime: 60_000,
    retry: 1
  })

  if (!providers?.google_enabled) {
    return null
  }

  const label = customLabel ?? (mode === 'signup' ? 'Sign up with Google' : 'Continue with Google')

  const handleClick = () => {
    setRedirecting(true)
    window.location.assign(getGoogleAuthStartUrl(nextPath))
  }

  const buttonNode = (
    <Button
      type='button'
      fullWidth={layout === 'block'}
      variant='outlined'
      color='inherit'
      size={size}
      disabled={redirecting}
      onClick={handleClick}
      startIcon={<GoogleLogo size={size === 'small' ? 16 : 18} />}
      data-testid={testId}
      className='shrink-0 whitespace-nowrap'
      sx={{
        borderColor: 'divider',
        bgcolor: 'background.paper',
        fontWeight: 600,
        textTransform: 'none',
        borderRadius: 2.5,
        ...(layout === 'block' ? { py: 1.25 } : { px: size === 'small' ? 1.5 : 2 }),
        '&:hover': {
          borderColor: 'text.secondary',
          bgcolor: 'action.hover'
        }
      }}
    >
      {redirecting ? 'Redirecting...' : label}
    </Button>
  )

  if (layout === 'inline') {
    return buttonNode
  }

  return (
    <Box className='mb-4 flex flex-col gap-4'>
      {buttonNode}

      <Divider>
        <Typography variant='caption' color='text.secondary' fontWeight={600}>
          or continue with email
        </Typography>
      </Divider>
    </Box>
  )
}
