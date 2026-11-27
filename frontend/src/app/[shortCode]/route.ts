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
  const sQuery = request.nextUrl.searchParams.get('s')
  const sParam = sQuery ? `?s=${encodeURIComponent(sQuery)}` : ''
  const targetBackendUrl = `${backendBase.replace(/\/+$/, '')}/${encodeURIComponent(shortCode)}${sParam}`

  const forwardHeaders = new Headers()
  const cookieHeader = request.headers.get('cookie')
  if (cookieHeader) forwardHeaders.set('cookie', cookieHeader)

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

  // 1. Geolocation resolution: prioritize request.geo (Vercel Edge/Serverless) then headers
  const geoCountry =
    request.geo?.country ||
    request.headers.get('x-vercel-ip-country') ||
    request.headers.get('x-country-code') ||
    request.headers.get('cf-ipcountry')

  if (geoCountry) {
    forwardHeaders.set('x-vercel-ip-country', geoCountry)
    forwardHeaders.set('x-country-code', geoCountry)
  }

  const rawCity =
    request.geo?.city ||
    request.headers.get('x-vercel-ip-city') ||
    request.headers.get('cf-ipcity') ||
    request.headers.get('x-geo-city')

  if (rawCity) {
    try {
      forwardHeaders.set('x-vercel-ip-city', decodeURIComponent(rawCity))
    } catch {
      forwardHeaders.set('x-vercel-ip-city', rawCity)
    }
  }

  const geoLat =
    request.geo?.latitude ||
    request.headers.get('x-vercel-ip-latitude') ||
    request.headers.get('cf-iplatitude') ||
    request.headers.get('x-geo-lat')

  if (geoLat) {
    forwardHeaders.set('x-vercel-ip-latitude', geoLat)
  }

  const geoLon =
    request.geo?.longitude ||
    request.headers.get('x-vercel-ip-longitude') ||
    request.headers.get('cf-iplongitude') ||
    request.headers.get('x-geo-lon')

  if (geoLon) {
    forwardHeaders.set('x-vercel-ip-longitude', geoLon)
  }

  // 2. Client IP resolution: prioritize request.ip then forwarded headers
  const clientIp =
    request.ip ||
    request.headers.get('x-forwarded-for')?.split(',')[0].trim() ||
    request.headers.get('x-real-ip')

  if (clientIp) {
    forwardHeaders.set('x-real-ip', clientIp)
    const existingFwd = request.headers.get('x-forwarded-for')
    forwardHeaders.set(
      'x-forwarded-for',
      existingFwd ? `${clientIp}, ${existingFwd}` : clientIp
    )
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

    if (backendRes.status === 200) {
      const contentType = backendRes.headers.get('content-type') || ''
      if (contentType.includes('text/html')) {
        const html = await backendRes.text()
        return new NextResponse(html, {
          status: 200,
          headers: {
            'Content-Type': contentType,
            'Cache-Control': 'no-store, must-revalidate',
            'X-Content-Type-Options': 'nosniff'
          }
        })
      }
    }

    if (backendRes.status === 302) {
      const location = backendRes.headers.get('location')
      if (location && isSafeHttpUrl(location)) {
        const resHeaders = new Headers({
          Location: location,
          'Cache-Control': 'no-store, must-revalidate',
          Pragma: 'no-cache'
        })
        const setCookies =
          typeof backendRes.headers.getSetCookie === 'function'
            ? backendRes.headers.getSetCookie()
            : []
        if (setCookies.length > 0) {
          for (const sc of setCookies) resHeaders.append('set-cookie', sc)
        } else {
          const singleCookie = backendRes.headers.get('set-cookie')
          if (singleCookie) resHeaders.set('set-cookie', singleCookie)
        }

        return new NextResponse(null, {
          status: 302,
          headers: resHeaders
        })
      }
    }

    if (backendRes.status === 423) {
      const payload = (await backendRes.json().catch(() => null)) as {
        data?: { reason?: string; short_code?: string }
      } | null
      const reason = payload?.data?.reason
      const sSuffix = sQuery ? `&s=${encodeURIComponent(sQuery)}` : ''

      if (reason === 'password_required') {
        return NextResponse.redirect(
          new URL(`/unlock?code=${encodeURIComponent(shortCode)}${sSuffix}`, request.url),
          302
        )
      }
      if (reason === 'burn_confirmation') {
        return NextResponse.redirect(
          new URL(`/burn-confirm?code=${encodeURIComponent(shortCode)}${sSuffix}`, request.url),
          302
        )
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
