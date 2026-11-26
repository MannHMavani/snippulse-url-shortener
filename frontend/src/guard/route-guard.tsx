'use client'

import { useEffect } from 'react'
import type { ReactNode } from 'react'

import { usePathname, useRouter } from 'next/navigation'

import Box from '@mui/material/Box'
import CircularProgress from '@mui/material/CircularProgress'

import { useAuth } from '@/hooks/useAuth'

interface RouteGuardProps {
  children: ReactNode
  requiredAuth?: boolean
}

export default function RouteGuard({ children, requiredAuth = true }: RouteGuardProps) {
  const router = useRouter()
  const pathname = usePathname()
  const { isAuthenticated, isLoading } = useAuth()

  useEffect(() => {
    if (!isLoading && requiredAuth && !isAuthenticated) {
      const safePath = pathname && pathname.startsWith('/') ? pathname : '/dashboard'
      router.replace(`/login?next=${encodeURIComponent(safePath)}`)
    }
  }, [isAuthenticated, isLoading, pathname, requiredAuth, router])

  if (requiredAuth && (isLoading || !isAuthenticated)) {
    return (
      <Box
        className='flex min-h-screen items-center justify-center'
        sx={{ bgcolor: 'background.default', color: 'text.primary' }}
      >
        <CircularProgress size={36} />
      </Box>
    )
  }

  return <>{children}</>
}
