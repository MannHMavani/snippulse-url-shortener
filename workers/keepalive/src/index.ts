interface Env {
  HEALTH_URL: string
}

interface ScheduledController {
  cron: string
  scheduledTime: number
  noRetry(): void
}

interface ExecutionContext {
  waitUntil(promise: Promise<unknown>): void
  passThroughOnException(): void
}

async function pingHealth(healthUrl: string): Promise<void> {
  try {
    const res = await fetch(healthUrl, {
      method: 'GET',
      headers: {
        Accept: 'application/json',
        'User-Agent': 'snippulse-keepalive-worker/1.0'
      },
      signal: AbortSignal.timeout(15_000)
    })

    if (!res.ok) {
      console.error(`Keepalive ping failed: HTTP ${res.status} for ${healthUrl}`)
      return
    }

    console.log(`Keepalive ping OK: HTTP ${res.status} for ${healthUrl}`)
  } catch (err) {
    console.error('Keepalive ping error:', err)
  }
}

const worker = {
  async scheduled(_controller: ScheduledController, env: Env, ctx: ExecutionContext): Promise<void> {
    const target = env.HEALTH_URL?.trim()
    if (!target) {
      console.error('HEALTH_URL variable is not configured.')
      return
    }
    ctx.waitUntil(pingHealth(target))
  },

  async fetch(_request: Request, env: Env): Promise<Response> {
    return Response.json({
      service: 'snippulse-keepalive',
      schedule: '*/5 * * * *',
      target: env.HEALTH_URL
    })
  }
}

export default worker
