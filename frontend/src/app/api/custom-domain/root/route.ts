import { NextResponse } from 'next/server'
import type { NextRequest } from 'next/server'

import { isSafeHttpUrl } from '@/utils/urlUtils'

export async function GET(request: NextRequest) {
  const queryHost = request.nextUrl.searchParams.get('host')
  const forwardedHost = request.headers.get('x-forwarded-host')
  const host =
    queryHost?.trim() ||
    forwardedHost?.split(',')[0].trim() ||
    request.headers.get('host')?.replace(/:\d+$/, '') ||
    request.nextUrl.hostname

  const backendBase = process.env.BACKEND_INTERNAL_URL || 'http://127.0.0.1:8000'
  const targetUrl = `${backendBase.replace(/\/+$/, '')}/api/v1/domains/resolve-root?host=${encodeURIComponent(host)}`

  try {
    const res = await fetch(targetUrl, {
      method: 'GET',
      headers: {
        Accept: 'application/json'
      },
      cache: 'no-store',
      signal: AbortSignal.timeout(3000)
    })

    if (res.ok) {
      const body = await res.json()
      const data = body?.data
      if (data?.found && data?.root_redirect_url && isSafeHttpUrl(data.root_redirect_url)) {
        return NextResponse.redirect(data.root_redirect_url, 302)
      }
    }
  } catch {
    // Fall back to link-unavailable on timeout or error
  }

  return NextResponse.redirect(new URL('/link-unavailable?reason=not_found', request.url), 302)
}
