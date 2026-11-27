import { NextResponse } from 'next/server'
import type { NextRequest } from 'next/server'

const SESSION_COOKIE_CANDIDATES = [
  '__Host-access_token',
  '__Host-refresh_token',
  'urlshort_access_token',
  'urlshort_refresh_token'
]

const PRIMARY_HOSTS = new Set([
  'localhost',
  '127.0.0.1',
  '::1',
  'testserver',
  'snippulse.vercel.app',
  'snippulse-url-shortener.vercel.app',
  ...(process.env.VERCEL_URL ? [process.env.VERCEL_URL.trim().toLowerCase()] : []),
  ...(process.env.VERCEL_PROJECT_PRODUCTION_URL
    ? [process.env.VERCEL_PROJECT_PRODUCTION_URL.trim().toLowerCase()]
    : []),
  ...(process.env.VERCEL_BRANCH_URL
    ? [process.env.VERCEL_BRANCH_URL.trim().toLowerCase()]
    : []),
  ...(process.env.NEXT_PUBLIC_PRIMARY_HOSTS
    ? process.env.NEXT_PUBLIC_PRIMARY_HOSTS.split(',').map(h => h.trim().toLowerCase())
    : [])
])

function extractRequestHost(request: NextRequest): string {
  const forwardedHost = request.headers.get('x-forwarded-host')
  const rawHost =
    forwardedHost?.split(',')[0].trim() ||
    request.headers.get('host') ||
    request.nextUrl.hostname
  const hostWithoutPort = rawHost.replace(/:\d+$/, '').trim().toLowerCase()
  return hostWithoutPort.replace(/\.$/, '')
}

function isCustomDomain(request: NextRequest): boolean {
  const host = extractRequestHost(request)
  if (!host || PRIMARY_HOSTS.has(host)) return false
  if (host.endsWith('.vercel.app') || host.endsWith('.onrender.com')) return false
  return true
}

function generateNonce(): string {
  const bytes = new Uint8Array(16)
  crypto.getRandomValues(bytes)
  let binary = ''
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i])
  }
  return btoa(binary)
}

function hasSessionCookie(request: NextRequest): boolean {
  return SESSION_COOKIE_CANDIDATES.some(name => Boolean(request.cookies.get(name)?.value))
}

function buildCspHeader(nonce: string): string {
  const isDev = process.env.NODE_ENV === 'development'
  // Strict script-src with per-request nonce; never allow unsafe-inline scripts.
  // In Next.js dev mode only, webpack react-refresh requires unsafe-eval.
  const scriptSrc = isDev
    ? `script-src 'self' 'nonce-${nonce}' 'unsafe-eval'`
    : `script-src 'self' 'nonce-${nonce}'`

  return [
    "default-src 'self'",
    scriptSrc,
    `style-src 'self' 'nonce-${nonce}'`,
    "style-src-attr 'unsafe-inline'",
    "img-src 'self' data: blob: https:",
    "font-src 'self' data:",
    "connect-src 'self'",
    "frame-ancestors 'none'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'"
  ].join('; ')
}

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl
  const isCustom = isCustomDomain(request)

  if (isCustom) {
    // Custom domains are purely for branded short link routing.
    // Block dashboard, auth flows, and admin views from custom hosts.
    if (
      pathname.startsWith('/dashboard') ||
      pathname === '/login' ||
      pathname === '/register' ||
      pathname === '/forgot-password' ||
      pathname === '/reset-password'
    ) {
      return NextResponse.redirect(new URL('/link-unavailable?reason=not_found', request.url), 302)
    }

    // Rewrite custom domain root to edge resolution handler
    if (pathname === '/') {
      const host = extractRequestHost(request)
      const edgeUrl = request.nextUrl.clone()
      edgeUrl.pathname = '/api/custom-domain/root'
      if (host) edgeUrl.searchParams.set('host', host)
      return NextResponse.rewrite(edgeUrl, {
        request: {
          headers: request.headers
        }
      })
    }
  }

  // Early auth redirect for protected dashboard routes when session cookies are absent.
  if (pathname.startsWith('/dashboard') && !hasSessionCookie(request)) {
    const loginUrl = request.nextUrl.clone()
    loginUrl.pathname = '/login'
    const safeNext = pathname.startsWith('/') && !pathname.startsWith('//') ? pathname : '/dashboard'
    loginUrl.searchParams.set('next', safeNext)
    return NextResponse.redirect(loginUrl)
  }

  const nonce = generateNonce()
  const requestHeaders = new Headers(request.headers)
  requestHeaders.set('x-nonce', nonce)

  // Propagate Vercel edge geolocation and client IP to downstream route handlers
  if (request.geo?.country) {
    requestHeaders.set('x-vercel-ip-country', request.geo.country)
    requestHeaders.set('x-country-code', request.geo.country)
  }
  if (request.geo?.city) {
    requestHeaders.set('x-vercel-ip-city', request.geo.city)
  }
  if (request.geo?.latitude) {
    requestHeaders.set('x-vercel-ip-latitude', request.geo.latitude)
  }
  if (request.geo?.longitude) {
    requestHeaders.set('x-vercel-ip-longitude', request.geo.longitude)
  }
  if (request.ip) {
    requestHeaders.set('x-real-ip', request.ip)
    const existingFwd = requestHeaders.get('x-forwarded-for')
    requestHeaders.set('x-forwarded-for', existingFwd ? `${request.ip}, ${existingFwd}` : request.ip)
  }

  const response = NextResponse.next({
    request: {
      headers: requestHeaders
    }
  })

  response.headers.set('Content-Security-Policy', buildCspHeader(nonce))
  response.headers.set('X-Content-Type-Options', 'nosniff')
  response.headers.set('X-Frame-Options', 'DENY')
  response.headers.set('Referrer-Policy', 'strict-origin-when-cross-origin')
  response.headers.set('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')
  response.headers.set('X-Permitted-Cross-Domain-Policies', 'none')

  if (request.nextUrl.protocol === 'https:') {
    response.headers.set('Strict-Transport-Security', 'max-age=31536000; includeSubDomains')
  }

  if (pathname.startsWith('/dashboard')) {
    response.headers.set('Cache-Control', 'no-store')
  }

  return response
}

export const config = {
  matcher: ['/((?!_next/static|_next/image|favicon.ico|api/v1).*)']
}
