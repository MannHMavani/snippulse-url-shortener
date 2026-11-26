'use client'

import { useState } from 'react'
import type { ReactNode } from 'react'

import { addCollection } from '@iconify/react/offline'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

import { AuthProvider } from '@/context/AuthContext'
import { ThemeModeProvider } from '@/context/ThemeModeContext'
import type { ThemePreference } from '@/context/ThemeModeContext'
import { ToastProvider } from '@/context/ToastContext'
import bundledIcons from '@configs/bundledIcons.json'
import ThemeRegistry from '@core/theme/ThemeProvider'

addCollection(bundledIcons)

interface ProvidersProps {
  children: ReactNode
  nonce?: string
  initialThemePreference?: ThemePreference
}

export default function Providers({
  children,
  nonce,
  initialThemePreference = 'system'
}: ProvidersProps) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            retry: 1,
            staleTime: 15_000,
            refetchOnWindowFocus: false
          }
        }
      })
  )

  return (
    <ThemeModeProvider initialPreference={initialThemePreference}>
      <ThemeRegistry nonce={nonce}>
        <QueryClientProvider client={queryClient}>
          <ToastProvider>
            <AuthProvider>{children}</AuthProvider>
          </ToastProvider>
        </QueryClientProvider>
      </ThemeRegistry>
    </ThemeModeProvider>
  )
}
