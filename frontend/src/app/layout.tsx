import type { ReactNode } from 'react'

import { cookies, headers } from 'next/headers'

import { THEME_COOKIE_NAME, parseThemePreference } from '@/utils/themeMode'
import Providers from '@components/Providers'
import themeConfig from '@configs/themeConfig'
import '@/app/globals.css'

export const metadata = {
  title: {
    default: `${themeConfig.appName} — Fast URL Shortener & Analytics`,
    template: `%s | ${themeConfig.appName}`
  },
  description: themeConfig.description
}

export default function RootLayout({ children }: { children: ReactNode }) {
  const nonce = headers().get('x-nonce') || undefined
  const cookiePref = cookies().get(THEME_COOKIE_NAME)?.value
  const initialThemePreference = parseThemePreference(cookiePref)

  return (
    <html lang='en' className={initialThemePreference === 'dark' ? 'dark' : undefined}>
      <body className='min-h-screen antialiased'>
        <Providers nonce={nonce} initialThemePreference={initialThemePreference}>
          {children}
        </Providers>
      </body>
    </html>
  )
}
