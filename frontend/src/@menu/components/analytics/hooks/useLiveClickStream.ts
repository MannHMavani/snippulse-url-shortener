'use client'

import { useCallback, useEffect, useRef, useState } from 'react'

import api from '@/api/api'
import type {
  LiveClickEvent,
  LiveSnapshotPayload
} from '@menu/components/analytics/types/analyticsTypes'

export type LiveStreamStatus = 'connecting' | 'live' | 'paused' | 'reconnecting' | 'error'

export interface ActiveMapBeacon {
  id: string
  eventKey: string
  iso2: string
  shortCode: string
  domain?: string | null
  city?: string | null
  latitude?: number | null
  longitude?: number | null
  browser: string
  os: string
  deviceType: string
  referrerDomain: string | null
  clickedAt: string
  createdAtMs: number
}

interface UseLiveClickStreamOptions {
  linkId?: number | null
  domainId?: number | null
  enabled?: boolean
}

const MAX_FEED_ITEMS = 100
export const BEACON_HOT_MS = 6000
export const BEACON_TTL_MS = 36000
const MAX_ACTIVE_BEACONS = 40

export function buildLiveEventKey(ev: LiveClickEvent): string {
  return `${ev.short_url_id}-${ev.clicked_at}-${ev.country ?? 'xx'}-${ev.browser}-${ev.os}`
}

export function useLiveClickStream({
  linkId = null,
  domainId = null,
  enabled = true
}: UseLiveClickStreamOptions = {}) {
  const [status, setStatus] = useState<LiveStreamStatus>(enabled ? 'connecting' : 'paused')
  const [paused, setPaused] = useState(false)
  const [clicks, setClicks] = useState<LiveClickEvent[]>([])
  const [countryCounts, setCountryCounts] = useState<Record<string, number>>({})
  const [unresolvedCount, setUnresolvedCount] = useState(0)
  const [lastUnresolvedAtMs, setLastUnresolvedAtMs] = useState<number | null>(null)
  const [beacons, setBeacons] = useState<ActiveMapBeacon[]>([])
  const [sessionClicks, setSessionClicks] = useState(0)

  const pausedRef = useRef(paused)
  pausedRef.current = paused

  const refreshAttemptedRef = useRef(false)
  const beaconCounterRef = useRef(0)

  useEffect(() => {
    const timer = setInterval(() => {
      const cutoff = Date.now() - BEACON_TTL_MS
      setBeacons(prev => {
        const filtered = prev.filter(item => item.createdAtMs > cutoff)
        return filtered.length === prev.length ? prev : filtered
      })
    }, 1000)
    return () => clearInterval(timer)
  }, [])

  useEffect(() => {
    if (!enabled) {
      setStatus('paused')
      return
    }

    let closed = false
    let source: EventSource | null = null
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null

    const connect = () => {
      if (closed) return
      setStatus(prev => (prev === 'reconnecting' ? 'reconnecting' : 'connecting'))

      const params = new URLSearchParams()
      if (linkId !== null) params.set('link_id', String(linkId))
      if (domainId !== null) params.set('domain_id', String(domainId))
      const qs = params.toString()
      const url = qs ? `/api/analytics/live?${qs}` : '/api/analytics/live'
      source = new EventSource(url)

      source.addEventListener('open', () => {
        if (closed) return
        refreshAttemptedRef.current = false
        setStatus(pausedRef.current ? 'paused' : 'live')
      })

      source.addEventListener('snapshot', evt => {
        if (closed) return
        try {
          const payload = JSON.parse((evt as MessageEvent).data) as LiveSnapshotPayload
          setClicks(payload.recent_clicks.slice(0, MAX_FEED_ITEMS))
          setCountryCounts(payload.country_counts ?? {})
          setUnresolvedCount(payload.unresolved_count ?? 0)
          setSessionClicks(0)
          setBeacons([])
          setStatus(pausedRef.current ? 'paused' : 'live')
        } catch {
          // Ignore malformed snapshot frame
        }
      })

      source.addEventListener('click', evt => {
        if (closed || pausedRef.current) return
        try {
          const item = JSON.parse((evt as MessageEvent).data) as LiveClickEvent
          setClicks(prev => [item, ...prev].slice(0, MAX_FEED_ITEMS))
          setSessionClicks(prev => prev + 1)

          if (item.country) {
            const iso2 = item.country.toUpperCase()
            setCountryCounts(prev => ({
              ...prev,
              [iso2]: (prev[iso2] ?? 0) + 1
            }))
            beaconCounterRef.current += 1
            const beacon: ActiveMapBeacon = {
              id: `${iso2}-${beaconCounterRef.current}`,
              eventKey: buildLiveEventKey(item),
              iso2,
              shortCode: item.short_code,
              domain: item.domain ?? null,
              city: item.city ?? null,
              latitude: item.latitude ?? null,
              longitude: item.longitude ?? null,
              browser: item.browser,
              os: item.os,
              deviceType: item.device_type,
              referrerDomain: item.referrer_domain,
              clickedAt: item.clicked_at,
              createdAtMs: Date.now()
            }
            setBeacons(prev => [beacon, ...prev].slice(0, MAX_ACTIVE_BEACONS))
          } else {
            setUnresolvedCount(prev => prev + 1)
            setLastUnresolvedAtMs(Date.now())
          }
        } catch {
          // Ignore malformed click frame
        }
      })

      source.onerror = async () => {
        if (closed) return
        source?.close()
        source = null
        setStatus('reconnecting')

        if (!refreshAttemptedRef.current) {
          refreshAttemptedRef.current = true
          try {
            await api.post('/auth/refresh')
          } catch {
            // Session expired or backend unavailable; fall through to retry backoff
          }
        }

        if (!closed) {
          reconnectTimer = setTimeout(connect, 3000)
        }
      }
    }

    connect()

    return () => {
      closed = true
      if (reconnectTimer) clearTimeout(reconnectTimer)
      source?.close()
    }
  }, [linkId, domainId, enabled])

  const togglePause = useCallback(() => {
    setPaused(prev => {
      const next = !prev
      setStatus(next ? 'paused' : 'live')
      return next
    })
  }, [])

  const clearFeed = useCallback(() => {
    setClicks([])
    setSessionClicks(0)
    setBeacons([])
  }, [])

  return {
    status: paused ? 'paused' : status,
    paused,
    togglePause,
    clearFeed,
    clicks,
    countryCounts,
    unresolvedCount,
    lastUnresolvedAtMs,
    beacons,
    sessionClicks
  }
}
