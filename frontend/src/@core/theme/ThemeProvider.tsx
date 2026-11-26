'use client'

import { useMemo, useState } from 'react'
import type { ReactNode } from 'react'

import { useServerInsertedHTML } from 'next/navigation'

import createCache from '@emotion/cache'
import { CacheProvider } from '@emotion/react'
import CssBaseline from '@mui/material/CssBaseline'
import { ThemeProvider as MuiThemeProvider } from '@mui/material/styles'

import { useThemeMode } from '@/context/ThemeModeContext'
import { buildAppTheme } from '@core/theme/theme'

interface ThemeRegistryProps {
  children: ReactNode
  nonce?: string
}

export default function ThemeRegistry({ children, nonce }: ThemeRegistryProps) {
  const { resolvedMode } = useThemeMode()
  const theme = useMemo(() => buildAppTheme(resolvedMode), [resolvedMode])

  const [{ cache, flush }] = useState(() => {
    const emotionCache = createCache({
      key: 'mui',
      nonce,
      prepend: true
    })
    emotionCache.compat = true
    const prevInsert = emotionCache.insert
    let inserted: string[] = []
    emotionCache.insert = (...args) => {
      const serialized = args[1]
      if (emotionCache.inserted[serialized.name] === undefined) {
        inserted.push(serialized.name)
      }
      return prevInsert(...args)
    }
    const flushFn = () => {
      const prevInserted = inserted
      inserted = []
      return prevInserted
    }
    return { cache: emotionCache, flush: flushFn }
  })

  useServerInsertedHTML(() => {
    const names = flush()
    if (names.length === 0) return null
    let styles = ''
    for (const name of names) {
      styles += cache.inserted[name]
    }
    return (
      <style
        key={cache.key}
        data-emotion={`${cache.key} ${names.join(' ')}`}
        nonce={nonce}
        // Safe: CSS serialized strictly by Emotion from static theme/component styles.
        dangerouslySetInnerHTML={{ __html: styles }}
      />
    )
  })

  return (
    <CacheProvider value={cache}>
      <MuiThemeProvider theme={theme}>
        <CssBaseline />
        {children}
      </MuiThemeProvider>
    </CacheProvider>
  )
}
