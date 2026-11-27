'use client'

import { useEffect, useMemo, useRef, useState } from 'react'

import { Icon } from '@iconify/react/offline'
import { useTheme } from '@mui/material/styles'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import ButtonGroup from '@mui/material/ButtonGroup'
import Chip from '@mui/material/Chip'
import IconButton from '@mui/material/IconButton'
import Tooltip from '@mui/material/Tooltip'
import Typography from '@mui/material/Typography'

import { formatNumber, formatRelativeTime } from '@/utils/formatters'
import {
  clampViewport,
  DEFAULT_MAP_VIEWPORT,
  MAP_REGION_PRESETS,
  resolveBeaconCoordinates
} from '@menu/components/analytics/data/geoProjection'
import type { SvgViewport } from '@menu/components/analytics/data/geoProjection'
import {
  COUNTRY_BY_ISO2,
  WORLD_COUNTRIES,
  WORLD_MAP_HEIGHT,
  WORLD_MAP_WIDTH
} from '@menu/components/analytics/data/worldMapData'
import { BEACON_HOT_MS } from '@menu/components/analytics/hooks/useLiveClickStream'
import type { ActiveMapBeacon } from '@menu/components/analytics/hooks/useLiveClickStream'

interface WorldClickMapProps {
  countryCounts: Record<string, number>
  unresolvedCount: number
  lastUnresolvedAtMs?: number | null
  beacons: ActiveMapBeacon[]
  selectedCountry: string | null
  onSelectCountry: (iso2: string | null) => void
  onSelectBeacon?: (eventKey: string | null) => void
  compact?: boolean
}

const MAX_FLOATING_CALLOUTS = 4

export default function WorldClickMap({
  countryCounts,
  unresolvedCount,
  lastUnresolvedAtMs = null,
  beacons,
  selectedCountry,
  onSelectCountry,
  onSelectBeacon,
  compact = false
}: WorldClickMapProps) {
  const theme = useTheme()
  const isDark = theme.palette.mode === 'dark'
  const svgRef = useRef<SVGSVGElement | null>(null)

  const [hoveredIso, setHoveredIso] = useState<string | null>(null)
  const [viewport, setViewport] = useState<SvgViewport>(DEFAULT_MAP_VIEWPORT)
  const [activePreset, setActivePreset] = useState<string>('world')
  const [dragging, setDragging] = useState(false)
  const [dragOrigin, setDragOrigin] = useState<{
    clientX: number
    clientY: number
    vpX: number
    vpY: number
  } | null>(null)
  const [inspectedBeacon, setInspectedBeacon] = useState<ActiveMapBeacon | null>(null)
  const [nowMs, setNowMs] = useState(() => Date.now())

  useEffect(() => {
    if (beacons.length === 0 && !lastUnresolvedAtMs) return
    const timer = setInterval(() => setNowMs(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [beacons.length, lastUnresolvedAtMs])

  const zoom = WORLD_MAP_WIDTH / viewport.w
  const unresolvedFlashing =
    lastUnresolvedAtMs !== null && nowMs - lastUnresolvedAtMs < 4000

  const maxCount = useMemo(() => {
    const vals = Object.values(countryCounts)
    return vals.length > 0 ? Math.max(...vals, 1) : 1
  }, [countryCounts])

  const getCountryFill = (iso2: string, count: number, isHovered: boolean, isSelected: boolean) => {
    if (isSelected) return theme.palette.primary.main
    if (count > 0) {
      const intensity = Math.min(1, 0.25 + (Math.log1p(count) / Math.log1p(maxCount)) * 0.75)
      return isDark
        ? `rgba(129, 140, 248, ${intensity.toFixed(2)})`
        : `rgba(79, 70, 229, ${intensity.toFixed(2)})`
    }
    if (isHovered) {
      return isDark ? '#32312d' : '#e6e2d8'
    }
    return isDark ? '#252421' : '#edeae2'
  }

  const hoveredCountry = hoveredIso ? COUNTRY_BY_ISO2[hoveredIso] : null
  const hoveredCount = hoveredIso ? (countryCounts[hoveredIso] ?? 0) : 0

  const topCountries = useMemo(
    () =>
      Object.entries(countryCounts)
        .filter(([, count]) => count > 0)
        .sort((a, b) => b[1] - a[1])
        .slice(0, 5),
    [countryCounts]
  )

  const positionedBeacons = useMemo(() => {
    const perCountrySeen: Record<string, number> = {}
    return beacons
      .map(beacon => {
        const feature = COUNTRY_BY_ISO2[beacon.iso2]
        const slotIndex = perCountrySeen[beacon.iso2] ?? 0
        perCountrySeen[beacon.iso2] = slotIndex + 1
        const coords = resolveBeaconCoordinates(
          beacon.latitude,
          beacon.longitude,
          feature,
          slotIndex
        )
        if (!coords) return null
        const isHot = nowMs - beacon.createdAtMs <= BEACON_HOT_MS
        return { beacon, coords, isHot }
      })
      .filter((item): item is NonNullable<typeof item> => item !== null)
  }, [beacons, nowMs])

  const hotCallouts = useMemo(
    () => positionedBeacons.filter(item => item.isHot).slice(0, MAX_FLOATING_CALLOUTS),
    [positionedBeacons]
  )

  const adjustZoomCenter = (factor: number) => {
    setActivePreset('')
    setViewport(prev => {
      const nextW = Math.max(WORLD_MAP_WIDTH / 4, Math.min(WORLD_MAP_WIDTH, prev.w / factor))
      const nextH = nextW * (WORLD_MAP_HEIGHT / WORLD_MAP_WIDTH)
      const cx = prev.x + prev.w / 2
      const cy = prev.y + prev.h / 2
      return clampViewport({ x: cx - nextW / 2, y: cy - nextH / 2, w: nextW, h: nextH })
    })
  }

  const applyPreset = (presetId: string, vp: SvgViewport) => {
    setActivePreset(presetId)
    setViewport(clampViewport(vp))
  }

  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    if (!svgRef.current) return
    e.preventDefault()
    const rect = svgRef.current.getBoundingClientRect()
    if (rect.width <= 0 || rect.height <= 0) return

    const relX = (e.clientX - rect.left) / rect.width
    const relY = (e.clientY - rect.top) / rect.height
    const factor = e.deltaY < 0 ? 1.18 : 1 / 1.18

    setActivePreset('')
    setViewport(prev => {
      const nextW = Math.max(WORLD_MAP_WIDTH / 4, Math.min(WORLD_MAP_WIDTH, prev.w / factor))
      const nextH = nextW * (WORLD_MAP_HEIGHT / WORLD_MAP_WIDTH)
      const focusX = prev.x + relX * prev.w
      const focusY = prev.y + relY * prev.h
      return clampViewport({
        x: focusX - relX * nextW,
        y: focusY - relY * nextH,
        w: nextW,
        h: nextH
      })
    })
  }

  const handleBeaconClick = (beacon: ActiveMapBeacon) => {
    setInspectedBeacon(prev => (prev?.id === beacon.id ? null : beacon))
    onSelectBeacon?.(beacon.eventKey)
  }

  return (
    <Box className='flex flex-col gap-3'>
      {/* Region Quick-Zoom Presets */}
      {!compact && (
        <Box className='flex flex-wrap items-center justify-between gap-2'>
          <Box
            role='group'
            aria-label='Map region presets'
            className='flex flex-wrap items-center gap-1.5'
          >
            {MAP_REGION_PRESETS.map(preset => (
              <Button
                key={preset.id}
                size='small'
                variant={activePreset === preset.id ? 'contained' : 'outlined'}
                onClick={() => applyPreset(preset.id, preset.viewport)}
                sx={{
                  fontSize: '0.75rem',
                  px: { xs: 1.15, sm: 1.5 },
                  py: 0.4,
                  minWidth: 0
                }}
              >
                {preset.label}
              </Button>
            ))}
          </Box>

          <Typography variant='caption' color='text.secondary' className='hidden sm:inline'>
            Scroll to zoom · Click pins to inspect
          </Typography>
          <Typography variant='caption' color='text.secondary' className='sm:hidden'>
            Pinch or +/- to zoom · Tap pins to inspect
          </Typography>
        </Box>
      )}

      <Box
        data-testid='world-click-map'
        className='relative overflow-hidden rounded-2xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)]'
        sx={{
          height: compact ? 270 : { xs: 280, sm: 370, md: 420 },
          cursor: zoom > 1.02 ? (dragging ? 'grabbing' : 'grab') : 'default',
          userSelect: 'none',
          touchAction: zoom > 1.02 ? 'none' : 'pan-y'
        }}
        onWheel={handleWheel}
        onTouchStart={e => {
          if (e.touches.length === 2) {
            const dx = e.touches[0].clientX - e.touches[1].clientX
            const dy = e.touches[0].clientY - e.touches[1].clientY
            setDragOrigin({
              clientX: Math.hypot(dx, dy),
              clientY: 0,
              vpX: viewport.x,
              vpY: viewport.y
            })
            return
          }
          if (e.touches.length === 1 && zoom > 1.02) {
            setDragging(true)
            setDragOrigin({
              clientX: e.touches[0].clientX,
              clientY: e.touches[0].clientY,
              vpX: viewport.x,
              vpY: viewport.y
            })
          }
        }}
        onTouchMove={e => {
          if (!svgRef.current) return
          const rect = svgRef.current.getBoundingClientRect()
          if (rect.width <= 0 || rect.height <= 0) return

          if (e.touches.length === 2 && dragOrigin && dragOrigin.clientY === 0 && dragOrigin.clientX > 0) {
            const dx = e.touches[0].clientX - e.touches[1].clientX
            const dy = e.touches[0].clientY - e.touches[1].clientY
            const dist = Math.hypot(dx, dy)
            const ratio = dist / dragOrigin.clientX
            const midX = ((e.touches[0].clientX + e.touches[1].clientX) / 2 - rect.left) / rect.width
            const midY = ((e.touches[0].clientY + e.touches[1].clientY) / 2 - rect.top) / rect.height
            setActivePreset('')
            setViewport(prev => {
              const nextW = Math.max(WORLD_MAP_WIDTH / 4, Math.min(WORLD_MAP_WIDTH, prev.w / Math.max(0.85, Math.min(1.15, ratio))))
              const nextH = nextW * (WORLD_MAP_HEIGHT / WORLD_MAP_WIDTH)
              const focusX = prev.x + midX * prev.w
              const focusY = prev.y + midY * prev.h
              return clampViewport({
                x: focusX - midX * nextW,
                y: focusY - midY * nextH,
                w: nextW,
                h: nextH
              })
            })
            setDragOrigin({ clientX: dist, clientY: 0, vpX: viewport.x, vpY: viewport.y })
            return
          }

          if (e.touches.length === 1 && dragging && dragOrigin && zoom > 1.02) {
            const dxSvg = ((e.touches[0].clientX - dragOrigin.clientX) / rect.width) * viewport.w
            const dySvg = ((e.touches[0].clientY - dragOrigin.clientY) / rect.height) * viewport.h
            setViewport(prev =>
              clampViewport({
                ...prev,
                x: dragOrigin.vpX - dxSvg,
                y: dragOrigin.vpY - dySvg
              })
            )
          }
        }}
        onTouchEnd={() => {
          setDragging(false)
          setDragOrigin(null)
        }}
        onMouseDown={e => {
          if (zoom <= 1.02) return
          setDragging(true)
          setDragOrigin({
            clientX: e.clientX,
            clientY: e.clientY,
            vpX: viewport.x,
            vpY: viewport.y
          })
        }}
        onMouseMove={e => {
          if (!dragging || !dragOrigin || !svgRef.current) return
          const rect = svgRef.current.getBoundingClientRect()
          if (rect.width <= 0 || rect.height <= 0) return
          const dxSvg = ((e.clientX - dragOrigin.clientX) / rect.width) * viewport.w
          const dySvg = ((e.clientY - dragOrigin.clientY) / rect.height) * viewport.h
          setViewport(prev =>
            clampViewport({
              ...prev,
              x: dragOrigin.vpX - dxSvg,
              y: dragOrigin.vpY - dySvg
            })
          )
        }}
        onMouseUp={() => {
          setDragging(false)
          setDragOrigin(null)
        }}
        onMouseLeave={() => {
          setDragging(false)
          setDragOrigin(null)
          setHoveredIso(null)
        }}
      >
        <svg
          ref={svgRef}
          viewBox={`${viewport.x.toFixed(1)} ${viewport.y.toFixed(1)} ${viewport.w.toFixed(1)} ${viewport.h.toFixed(1)}`}
          className='h-full w-full'
          role='img'
          aria-label='Interactive world click map'
        >
          <g>
            {WORLD_COUNTRIES.map(country => {
              const count = countryCounts[country.iso2] ?? 0
              const isHovered = hoveredIso === country.iso2
              const isSelected = selectedCountry === country.iso2
              return (
                <path
                  key={country.iso2}
                  data-country={country.iso2}
                  d={country.d}
                  fill={getCountryFill(country.iso2, count, isHovered, isSelected)}
                  stroke={
                    isSelected
                      ? theme.palette.warning.main
                      : isDark
                        ? '#191917'
                        : '#faf9f6'
                  }
                  strokeWidth={isSelected ? 1.3 / zoom : 0.65 / zoom}
                  style={{ cursor: 'pointer', transition: 'fill 180ms ease' }}
                  onMouseEnter={() => setHoveredIso(country.iso2)}
                  onClick={() => {
                    setInspectedBeacon(null)
                    onSelectCountry(selectedCountry === country.iso2 ? null : country.iso2)
                  }}
                />
              )
            })}
          </g>

          {/* Two-stage beacons: lingering geo-pins (6-36s) and hot pulsing beacons (0-6s) */}
          <g>
            {positionedBeacons.map(({ beacon, coords, isHot }) => {
              const pulseColor = theme.palette.secondary.main
              const isInspected = inspectedBeacon?.id === beacon.id
              return (
                <g
                  key={beacon.id}
                  data-testid={`map-beacon-${beacon.iso2}`}
                  data-beacon-stage={isHot ? 'hot' : 'lingering'}
                  transform={`translate(${coords.x}, ${coords.y})`}
                  style={{ cursor: 'pointer', opacity: isHot ? 1 : 0.62 }}
                  onClick={e => {
                    e.stopPropagation()
                    handleBeaconClick(beacon)
                  }}
                >
                  {isHot && (
                    <circle
                      r={7 / zoom}
                      fill='none'
                      stroke={pulseColor}
                      strokeWidth={2 / zoom}
                      className='snippulse-beacon-ring'
                    />
                  )}
                  <circle
                    r={(isHot ? 3.8 : 2.6) / zoom}
                    fill={isInspected ? theme.palette.warning.main : pulseColor}
                    stroke={theme.palette.background.paper}
                    strokeWidth={1.2 / zoom}
                  />
                </g>
              )
            })}
          </g>

          {/* Floating callouts for the newest 4 hot beacons */}
          <g pointerEvents='none'>
            {hotCallouts.map(({ beacon, coords }, idx) => {
              const slugText = beacon.domain
                ? `${beacon.domain}/${beacon.shortCode}`
                : `/${beacon.shortCode}`
              const placeText = beacon.city ? `${beacon.city}, ${beacon.iso2}` : beacon.iso2
              const label = `${slugText} · ${placeText}`
              const charWidth = 4.6
              const pillW = Math.min(180, Math.max(66, label.length * charWidth + 14))
              const pillH = 16
              const flipLeft = coords.x > WORLD_MAP_WIDTH - 190
              const yOffset = idx % 2 === 0 ? -22 : 10
              const scaleInv = 1 / zoom

              return (
                <g
                  key={`callout-${beacon.id}`}
                  data-testid={`map-callout-${beacon.iso2}`}
                  transform={`translate(${coords.x}, ${coords.y}) scale(${scaleInv})`}
                >
                  <g transform={`translate(${flipLeft ? -pillW - 6 : 8}, ${yOffset})`}>
                    <rect
                      x={0}
                      y={0}
                      width={pillW}
                      height={pillH}
                      rx={5}
                      fill={isDark ? 'rgba(25,25,23,0.92)' : 'rgba(255,255,255,0.94)'}
                      stroke={theme.palette.secondary.main}
                      strokeWidth={0.9}
                    />
                    <text
                      x={7}
                      y={11}
                      fontSize={8.5}
                      fontWeight={700}
                      fontFamily='ui-monospace, SFMono-Regular, Menlo, monospace'
                      fill={isDark ? '#f5f5f4' : '#1c1917'}
                    >
                      {label.length > 34 ? `${label.slice(0, 32)}…` : label}
                    </text>
                  </g>
                </g>
              )
            })}
          </g>
        </svg>

        {/* Top-left hover tooltip / active filter indicator */}
        <Box className='pointer-events-none absolute left-3 top-3 flex max-w-[calc(100%-24px)] flex-wrap items-center gap-2'>
          {hoveredCountry ? (
            <Box
              className='rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-1.5 shadow-sm'
              sx={{ backdropFilter: 'blur(6px)' }}
            >
              <Typography variant='caption' fontWeight={700} color='text.primary' display='block'>
                {hoveredCountry.name} ({hoveredCountry.iso2})
              </Typography>
              <Typography variant='caption' color='text.secondary' className='tabular-nums'>
                {formatNumber(hoveredCount)} click{hoveredCount === 1 ? '' : 's'}
              </Typography>
            </Box>
          ) : (
            <Box className='rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1 opacity-90'>
              <Typography variant='caption' color='text.secondary'>
                Click a country to filter feed
              </Typography>
            </Box>
          )}

          {selectedCountry && COUNTRY_BY_ISO2[selectedCountry] && (
            <Chip
              size='small'
              color='primary'
              label={`Filtered: ${COUNTRY_BY_ISO2[selectedCountry].name}`}
              onDelete={() => onSelectCountry(null)}
              sx={{ pointerEvents: 'auto', fontWeight: 600 }}
            />
          )}
        </Box>

        {/* Inspected Beacon Popover Card (Desktop sm+ floating overlay) */}
        {inspectedBeacon && (
          <Box
            data-testid='beacon-inspector-card'
            className='absolute right-3 top-3 z-10 hidden w-64 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3 shadow-md sm:block'
            sx={{ backdropFilter: 'blur(8px)' }}
          >
            <Box className='mb-1 flex items-start justify-between gap-2'>
              <Typography variant='caption' fontWeight={800} className='font-mono text-[var(--accent-text)]'>
                {inspectedBeacon.domain
                  ? `${inspectedBeacon.domain}/${inspectedBeacon.shortCode}`
                  : `/${inspectedBeacon.shortCode}`}
              </Typography>
              <IconButton
                size='small'
                aria-label='Close beacon inspector'
                onClick={() => {
                  setInspectedBeacon(null)
                  onSelectBeacon?.(null)
                }}
                sx={{ p: 0.25 }}
              >
                <Icon icon='tabler:x' width={14} />
              </IconButton>
            </Box>
            <Typography variant='caption' fontWeight={600} display='block' color='text.primary'>
              {inspectedBeacon.city
                ? `${inspectedBeacon.city}, ${COUNTRY_BY_ISO2[inspectedBeacon.iso2]?.name ?? inspectedBeacon.iso2}`
                : (COUNTRY_BY_ISO2[inspectedBeacon.iso2]?.name ?? inspectedBeacon.iso2)}
            </Typography>
            <Typography variant='caption' color='text.secondary' display='block' className='mt-1'>
              {inspectedBeacon.deviceType} · {inspectedBeacon.browser} on {inspectedBeacon.os}
            </Typography>
            <Typography variant='caption' color='text.secondary' display='block'>
              Referrer: {inspectedBeacon.referrerDomain || 'Direct'} ·{' '}
              {formatRelativeTime(inspectedBeacon.clickedAt)}
            </Typography>
          </Box>
        )}

        {/* Bottom-left unresolved/local traffic counter & choropleth density legend */}
        <Box className='pointer-events-none absolute bottom-3 left-3 flex flex-wrap items-center gap-2'>
          {unresolvedCount > 0 && (
            <Box
              data-testid='unresolved-geo-badge'
              className={`rounded-lg border px-2.5 py-1 transition-all ${
                unresolvedFlashing
                  ? 'border-[var(--accent-text)] bg-[var(--bg-surface)] shadow-sm'
                  : 'border-[var(--border-hairline)] bg-[var(--bg-surface)]'
              }`}
            >
              <Typography variant='caption' color='text.secondary' className='inline-flex items-center gap-1.5 tabular-nums'>
                {unresolvedFlashing && (
                  <Box
                    component='span'
                    className='snippulse-live-dot inline-block h-2 w-2 rounded-full bg-amber-500'
                  />
                )}
                Local / Unresolved Geo: <strong>{formatNumber(unresolvedCount)}</strong>
              </Typography>
            </Box>
          )}

          {!compact && (
            <Box
              data-testid='map-density-legend'
              className='hidden items-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1 sm:flex'
            >
              <Typography variant='caption' color='text.secondary' sx={{ fontSize: '0.68rem' }}>
                0
              </Typography>
              <Box
                sx={{
                  width: 64,
                  height: 7,
                  borderRadius: 99,
                  background: isDark
                    ? 'linear-gradient(90deg, #252421 0%, rgba(129,140,248,0.45) 50%, rgba(129,140,248,1) 100%)'
                    : 'linear-gradient(90deg, #edeae2 0%, rgba(79,70,229,0.45) 50%, rgba(79,70,229,1) 100%)'
                }}
              />
              <Typography variant='caption' color='text.secondary' className='tabular-nums' sx={{ fontSize: '0.68rem' }}>
                {formatNumber(maxCount)}
              </Typography>
            </Box>
          )}
        </Box>

        {/* Bottom-right zoom controls */}
        <Box className='absolute bottom-3 right-3 flex items-center gap-1 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-1 shadow-sm'>
          <Tooltip title='Zoom in'>
            <span>
              <IconButton
                size='small'
                aria-label='Zoom in map'
                onClick={() => adjustZoomCenter(1.4)}
                disabled={zoom >= 3.95}
              >
                <Icon icon='tabler:zoom-in' width={16} />
              </IconButton>
            </span>
          </Tooltip>
          <Tooltip title='Zoom out'>
            <span>
              <IconButton
                size='small'
                aria-label='Zoom out map'
                onClick={() => adjustZoomCenter(1 / 1.4)}
                disabled={zoom <= 1.02}
              >
                <Icon icon='tabler:zoom-out' width={16} />
              </IconButton>
            </span>
          </Tooltip>
          {zoom > 1.02 && (
            <Tooltip title='Reset zoom'>
              <IconButton
                size='small'
                aria-label='Reset map zoom'
                onClick={() => applyPreset('world', DEFAULT_MAP_VIEWPORT)}
              >
                <Icon icon='tabler:refresh' width={16} />
              </IconButton>
            </Tooltip>
          )}
        </Box>
      </Box>

      {/* Mobile Inspected Beacon Card (Docked below map on < sm to avoid overlay collisions) */}
      {inspectedBeacon && (
        <Box
          data-testid='beacon-inspector-card-mobile'
          className='rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3 shadow-sm sm:hidden'
        >
          <Box className='mb-1 flex items-start justify-between gap-2'>
            <Typography variant='caption' fontWeight={800} className='break-all font-mono text-[var(--accent-text)]'>
              {inspectedBeacon.domain
                ? `${inspectedBeacon.domain}/${inspectedBeacon.shortCode}`
                : `/${inspectedBeacon.shortCode}`}
            </Typography>
            <IconButton
              size='small'
              aria-label='Close beacon inspector'
              onClick={() => {
                setInspectedBeacon(null)
                onSelectBeacon?.(null)
              }}
              sx={{ p: 0.25 }}
            >
              <Icon icon='tabler:x' width={14} />
            </IconButton>
          </Box>
          <Typography variant='caption' fontWeight={600} display='block' color='text.primary'>
            {inspectedBeacon.city
              ? `${inspectedBeacon.city}, ${COUNTRY_BY_ISO2[inspectedBeacon.iso2]?.name ?? inspectedBeacon.iso2}`
              : (COUNTRY_BY_ISO2[inspectedBeacon.iso2]?.name ?? inspectedBeacon.iso2)}
          </Typography>
          <Typography variant='caption' color='text.secondary' display='block' className='mt-1'>
            {inspectedBeacon.deviceType} · {inspectedBeacon.browser} on {inspectedBeacon.os} ·{' '}
            {inspectedBeacon.referrerDomain || 'Direct'} ·{' '}
            {formatRelativeTime(inspectedBeacon.clickedAt)}
          </Typography>
        </Box>
      )}

      {/* Top Active Regions Strip */}
      {topCountries.length > 0 && (
        <Box className='flex flex-wrap items-center gap-1.5'>
          <Typography variant='caption' color='text.secondary' fontWeight={600} className='mr-1'>
            Top Regions:
          </Typography>
          {topCountries.map(([iso2, count]) => {
            const label = COUNTRY_BY_ISO2[iso2]?.name ?? iso2
            const isSelected = selectedCountry === iso2
            return (
              <Chip
                key={iso2}
                size='small'
                clickable
                color={isSelected ? 'primary' : 'default'}
                variant={isSelected ? 'filled' : 'outlined'}
                label={`${iso2} · ${label} (${formatNumber(count)})`}
                onClick={() => onSelectCountry(isSelected ? null : iso2)}
                sx={{ fontSize: '0.73rem', fontWeight: 600 }}
              />
            )
          })}
        </Box>
      )}
    </Box>
  )
}
