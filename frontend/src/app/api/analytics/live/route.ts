import { NextRequest } from 'next/server'

export const dynamic = 'force-dynamic'
export const runtime = 'nodejs'
export const maxDuration = 60

export async function GET(request: NextRequest) {
  const backendBase = (process.env.BACKEND_INTERNAL_URL || 'http://127.0.0.1:8000').replace(
    /\/$/,
    ''
  )
  const linkId = request.nextUrl.searchParams.get('link_id')
  const domainId = request.nextUrl.searchParams.get('domain_id')
  const target = new URL(`${backendBase}/api/v1/analytics/live`)
  if (linkId && /^\d+$/.test(linkId)) {
    target.searchParams.set('link_id', linkId)
  }
  if (domainId && /^\d+$/.test(domainId)) {
    target.searchParams.set('domain_id', domainId)
  }

  const forwardHeaders = new Headers()
  const cookieHeader = request.headers.get('cookie')
  if (cookieHeader) forwardHeaders.set('cookie', cookieHeader)
  const authHeader = request.headers.get('authorization')
  if (authHeader) forwardHeaders.set('authorization', authHeader)
  const apiKeyHeader = request.headers.get('x-api-key')
  if (apiKeyHeader) forwardHeaders.set('x-api-key', apiKeyHeader)
  forwardHeaders.set('accept', 'text/event-stream')

  let upstream: Response
  try {
    upstream = await fetch(target.toString(), {
      method: 'GET',
      headers: forwardHeaders,
      cache: 'no-store',
      signal: request.signal
    })
  } catch {
    return new Response(JSON.stringify({ message: 'Live analytics backend unreachable.' }), {
      status: 502,
      headers: { 'Content-Type': 'application/json' }
    })
  }

  if (!upstream.ok || !upstream.body) {
    const text = await upstream.text().catch(() => '')
    return new Response(text || JSON.stringify({ message: 'Unable to open live stream.' }), {
      status: upstream.status,
      headers: { 'Content-Type': upstream.headers.get('content-type') || 'application/json' }
    })
  }

  return new Response(upstream.body, {
    status: 200,
    headers: {
      'Content-Type': 'text/event-stream; charset=utf-8',
      'Cache-Control': 'no-cache, no-transform',
      Connection: 'keep-alive',
      'X-Accel-Buffering': 'no'
    }
  })
}
