import { NextResponse } from 'next/server'
import type { NextRequest } from 'next/server'

import { isSafeHttpUrl } from '@/utils/urlUtils'

interface BackendErrorPayload {
  data?: {
    reason?: string
    activates_at?: string
  }
}

const IGNORED_STATIC_PATHS = new Set([
  'favicon.ico',
  'robots.txt',
  'sitemap.xml'
])
const STATIC_EXT_PATTERN = /\.(ico|png|jpg|jpeg|svg|webp|map|txt|xml|json|css|js)$/i

export async function GET(
  request: NextRequest,
  { params }: { params: { shortCode: string } }
) {
  const shortCode = params.shortCode

  if (IGNORED_STATIC_PATHS.has(shortCode) || STATIC_EXT_PATTERN.test(shortCode)) {
    return new NextResponse(null, { status: 404 })
  }

  const backendBase = process.env.BACKEND_INTERNAL_URL || 'http://127.0.0.1:8000'
  const targetBackendUrl = `${backendBase.replace(/\/+$/, '')}/${encodeURIComponent(shortCode)}`

  const forwardHeaders = new Headers()
  const copyKeys = [
    'user-agent',
    'referer',
    'x-forwarded-for',
    'x-real-ip',
    'cf-ipcountry',
    'x-country-code',
    'x-vercel-ip-country',
    'cf-ipcity',
    'cf-iplatitude',
    'cf-iplongitude',
    'x-geo-city',
    'x-geo-lat',
    'x-geo-lon',
    'x-vercel-ip-latitude',
    'x-vercel-ip-longitude'
  ]
  for (const key of copyKeys) {
    const val = request.headers.get(key)
    if (val) forwardHeaders.set(key, val)
  }

  const rawVercelCity = request.headers.get('x-vercel-ip-city')
  if (rawVercelCity) {
    try {
      forwardHeaders.set('x-vercel-ip-city', decodeURIComponent(rawVercelCity))
    } catch {
      forwardHeaders.set('x-vercel-ip-city', rawVercelCity)
    }
  }

  const reqHost =
    request.headers.get('x-forwarded-host')?.split(',')[0].trim() ||
    request.headers.get('host')?.replace(/:\d+$/, '') ||
    request.nextUrl.hostname
  forwardHeaders.set('x-forwarded-host', reqHost)

  try {
    const backendRes = await fetch(targetBackendUrl, {
      method: 'GET',
      headers: forwardHeaders,
      redirect: 'manual',
      cache: 'no-store',
      signal: AbortSignal.timeout(8000)
    })

    if (backendRes.status === 302) {
      const location = backendRes.headers.get('location')
      if (location && isSafeHttpUrl(location)) {
        return new NextResponse(null, {
          status: 302,
          headers: {
            Location: location,
            'Cache-Control': 'no-store, must-revalidate',
            Pragma: 'no-cache'
          }
        })
      }
    }

    if (backendRes.status === 410) {
      const payload = (await backendRes.json().catch(() => null)) as BackendErrorPayload | null
      const reason = payload?.data?.reason || 'expired'
      const targetUrl = new URL('/link-unavailable', request.url)
      targetUrl.searchParams.set('reason', reason)
      if (reason === 'scheduled') {
        if (payload?.data?.activates_at) {
          targetUrl.searchParams.set('at', payload.data.activates_at)
        }
        targetUrl.searchParams.set('code', shortCode)
      }
      return NextResponse.redirect(targetUrl, 302)
    }

    if (backendRes.status === 404) {
      const payload = (await backendRes.json().catch(() => null)) as {
        data?: { custom_404_url?: string }
      } | null
      const custom404 = payload?.data?.custom_404_url
      if (custom404 && isSafeHttpUrl(custom404)) {
        return NextResponse.redirect(custom404, 302)
      }
      return NextResponse.redirect(
        new URL('/link-unavailable?reason=not_found', request.url),
        302
      )
    }
  } catch {
    // If backend connection fails, redirect to friendly unavailable page.
  }

  return NextResponse.redirect(
    new URL('/link-unavailable?reason=not_found', request.url),
    302
  )
}
