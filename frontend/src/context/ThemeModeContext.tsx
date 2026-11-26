'use client'

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'

import {
  THEME_COOKIE_NAME,
  type ResolvedThemeMode,
  type ThemePreference
} from '@/utils/themeMode'

export type { ResolvedThemeMode, ThemePreference }

interface ThemeModeContextValue {
  preference: ThemePreference
  resolvedMode: ResolvedThemeMode
  setPreference: (next: ThemePreference) => void
  cyclePreference: () => void
}

const ThemeModeContext = createContext<ThemeModeContextValue | undefined>(undefined)

interface ThemeModeProviderProps {
  children: ReactNode
  initialPreference?: ThemePreference
}

function writeThemeCookie(value: ThemePreference): void {
  if (typeof document === 'undefined') return
  const secureFlag = window.location.protocol === 'https:' ? '; Secure' : ''
  document.cookie = `${THEME_COOKIE_NAME}=${value}; Path=/; Max-Age=31536000; SameSite=Lax${secureFlag}`
}

export function ThemeModeProvider({
  children,
  initialPreference = 'system'
}: ThemeModeProviderProps) {
  const [preference, setPreferenceState] = useState<ThemePreference>(initialPreference)
  const [systemDark, setSystemDark] = useState<boolean>(false)

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
      return
    }
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    setSystemDark(media.matches)

    const onChange = (event: MediaQueryListEvent) => {
      setSystemDark(event.matches)
    }

    media.addEventListener('change', onChange)
    return () => media.removeEventListener('change', onChange)
  }, [])

  const resolvedMode: ResolvedThemeMode = useMemo(() => {
    if (preference === 'dark') return 'dark'
    if (preference === 'light') return 'light'
    return systemDark ? 'dark' : 'light'
  }, [preference, systemDark])

  useEffect(() => {
    if (typeof document === 'undefined') return
    const root = document.documentElement
    root.classList.toggle('dark', resolvedMode === 'dark')
    root.style.colorScheme = resolvedMode
  }, [resolvedMode])

  const setPreference = useCallback((next: ThemePreference) => {
    setPreferenceState(next)
    writeThemeCookie(next)
  }, [])

  const cyclePreference = useCallback(() => {
    setPreferenceState(prev => {
      const next: ThemePreference =
        prev === 'system' ? 'light' : prev === 'light' ? 'dark' : 'system'
      writeThemeCookie(next)
      return next
    })
  }, [])

  const value = useMemo<ThemeModeContextValue>(
    () => ({
      preference,
      resolvedMode,
      setPreference,
      cyclePreference
    }),
    [preference, resolvedMode, setPreference, cyclePreference]
  )

  return <ThemeModeContext.Provider value={value}>{children}</ThemeModeContext.Provider>
}

export function useThemeMode(): ThemeModeContextValue {
  const ctx = useContext(ThemeModeContext)
  if (!ctx) {
    throw new Error('useThemeMode must be used within ThemeModeProvider')
  }
  return ctx
}
