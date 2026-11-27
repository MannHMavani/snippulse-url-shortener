'use client'

import { useState } from 'react'

import { useTheme } from '@mui/material/styles'
import Box from '@mui/material/Box'
import Chip from '@mui/material/Chip'
import Typography from '@mui/material/Typography'

import { formatNumber, formatShortDate } from '@/utils/formatters'
import type { DailyClickPoint } from '@menu/components/analytics/types/analyticsTypes'

interface ClicksLineChartProps {
  series: DailyClickPoint[]
}

interface Point2D {
  x: number
  y: number
}

function buildSmoothPath(points: Point2D[], minY: number, maxY: number): string {
  if (points.length === 0) return ''
  if (points.length === 1) return `M ${points[0].x.toFixed(1)},${points[0].y.toFixed(1)}`

  const clampY = (y: number) => Math.max(minY, Math.min(maxY, y))
  let d = `M ${points[0].x.toFixed(1)},${points[0].y.toFixed(1)}`

  for (let i = 0; i < points.length - 1; i++) {
    const p0 = points[i - 1] ?? points[i]
    const p1 = points[i]
    const p2 = points[i + 1]
    const p3 = points[i + 2] ?? p2

    const tension = 0.2
    const cp1x = p1.x + (p2.x - p0.x) * tension
    const cp1y = clampY(p1.y + (p2.y - p0.y) * tension)
    const cp2x = p2.x - (p3.x - p1.x) * tension
    const cp2y = clampY(p2.y - (p3.y - p1.y) * tension)

    d += ` C ${cp1x.toFixed(1)},${cp1y.toFixed(1)} ${cp2x.toFixed(1)},${cp2y.toFixed(1)} ${p2.x.toFixed(1)},${p2.y.toFixed(1)}`
  }

  return d
}

export default function ClicksLineChart({ series }: ClicksLineChartProps) {
  const theme = useTheme()
  const isDark = theme.palette.mode === 'dark'

  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null)
  const [showClicks, setShowClicks] = useState(true)
  const [showUnique, setShowUnique] = useState(true)

  const clicksStroke = theme.palette.primary.main
  const uniqueStroke = theme.palette.secondary.main
  const gridColor = theme.palette.divider
  const axisLabelColor = theme.palette.text.secondary
  const dotStroke = theme.palette.background.paper

  if (series.length === 0) {
    return (
      <Box className='flex h-52 items-center justify-center rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)]'>
        <Typography variant='body2' color='text.secondary'>
          No click activity in this range yet.
        </Typography>
      </Box>
    )
  }

  const width = 760
  const height = 230
  const padX = 40
  const padY = 20
  const plotW = width - padX * 2
  const plotH = height - padY * 2
  const baseY = padY + plotH
  const peak = Math.max(
    ...series.map(p => Math.max(showClicks ? p.clicks : 0, showUnique ? p.unique_visitors : 0)),
    4
  )

  const clickCoords = series.map((pt, idx) => {
    const x = series.length === 1 ? padX + plotW / 2 : padX + (idx / (series.length - 1)) * plotW
    const y = padY + plotH - (pt.clicks / peak) * plotH
    return { x, y, pt }
  })

  const uniqueCoords = series.map((pt, idx) => {
    const x = series.length === 1 ? padX + plotW / 2 : padX + (idx / (series.length - 1)) * plotW
    const y = padY + plotH - (pt.unique_visitors / peak) * plotH
    return { x, y, pt }
  })

  const clickLinePath = buildSmoothPath(clickCoords, padY, baseY)
  const uniqueLinePath = buildSmoothPath(uniqueCoords, padY, baseY)
  const clickAreaPath = `${clickLinePath} L ${clickCoords[clickCoords.length - 1].x.toFixed(1)},${baseY.toFixed(1)} L ${clickCoords[0].x.toFixed(1)},${baseY.toFixed(1)} Z`

  const activePoint = hoveredIdx !== null ? clickCoords[hoveredIdx] : null
  const activeUnique = hoveredIdx !== null ? uniqueCoords[hoveredIdx] : null
  const labelStride = Math.max(1, Math.ceil(series.length / 7))

  const toggleClicks = () => {
    if (showClicks && !showUnique) return
    setShowClicks(prev => !prev)
  }

  const toggleUnique = () => {
    if (showUnique && !showClicks) return
    setShowUnique(prev => !prev)
  }

  return (
    <Box className='relative w-full'>
      <Box className='mb-3 flex flex-wrap items-center justify-end gap-2'>
        <Chip
          size='small'
          clickable
          onClick={toggleClicks}
          variant={showClicks ? 'filled' : 'outlined'}
          label='Total Clicks'
          sx={{
            fontWeight: 600,
            bgcolor: showClicks ? clicksStroke : 'transparent',
            color: showClicks ? theme.palette.primary.contrastText : 'text.secondary',
            '&:hover': {
              bgcolor: showClicks ? clicksStroke : 'action.hover'
            }
          }}
        />
        <Chip
          size='small'
          clickable
          onClick={toggleUnique}
          variant={showUnique ? 'filled' : 'outlined'}
          label='Unique Visitors'
          sx={{
            fontWeight: 600,
            bgcolor: showUnique ? uniqueStroke : 'transparent',
            color: showUnique ? theme.palette.secondary.contrastText : 'text.secondary',
            '&:hover': {
              bgcolor: showUnique ? uniqueStroke : 'action.hover'
            }
          }}
        />
      </Box>

      <Box className='relative w-full'>
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className='h-44 w-full overflow-visible sm:h-56'
          role='img'
          aria-label='Daily click and unique visitor chart'
        >
          {[0, 0.5, 1].map(ratio => {
            const y = padY + plotH * (1 - ratio)
            const tickVal = Math.round(peak * ratio)
            return (
              <g key={ratio}>
                <line
                  x1={padX}
                  y1={y}
                  x2={width - padX}
                  y2={y}
                  stroke={gridColor}
                  strokeDasharray='4 4'
                />
                <text
                  x={padX - 10}
                  y={y + 4}
                  textAnchor='end'
                  fontSize='11'
                  fill={axisLabelColor}
                >
                  {tickVal}
                </text>
              </g>
            )
          })}

          {showClicks && (
            <>
              <path
                d={clickAreaPath}
                fill={isDark ? 'rgba(129, 140, 248, 0.14)' : 'rgba(79, 70, 229, 0.10)'}
              />
              <path
                d={clickLinePath}
                fill='none'
                stroke={clicksStroke}
                strokeWidth='2.5'
                strokeLinecap='round'
              />
            </>
          )}

          {showUnique && (
            <path
              d={uniqueLinePath}
              fill='none'
              stroke={uniqueStroke}
              strokeWidth='2'
              strokeDasharray='5 3'
              strokeLinecap='round'
            />
          )}

          {activePoint && (
            <line
              x1={activePoint.x}
              y1={padY}
              x2={activePoint.x}
              y2={baseY}
              stroke={axisLabelColor}
              strokeDasharray='3 3'
              opacity={0.5}
            />
          )}

          {clickCoords.map((c, idx) => {
            const u = uniqueCoords[idx]
            const isHovered = hoveredIdx === idx
            const hitWidth = Math.max(16, plotW / Math.max(series.length, 1))
            return (
              <g key={c.pt.date}>
                {showClicks && (
                  <circle
                    cx={c.x}
                    cy={c.y}
                    r={isHovered ? 5 : 2.8}
                    fill={clicksStroke}
                    stroke={dotStroke}
                    strokeWidth='1.5'
                  />
                )}
                {showUnique && (
                  <circle
                    cx={u.x}
                    cy={u.y}
                    r={isHovered ? 4.5 : 2.5}
                    fill={uniqueStroke}
                    stroke={dotStroke}
                    strokeWidth='1.5'
                  />
                )}
                <rect
                  x={c.x - hitWidth / 2}
                  y={padY}
                  width={hitWidth}
                  height={plotH}
                  fill='transparent'
                  style={{ cursor: 'pointer' }}
                  onClick={() => setHoveredIdx(prev => (prev === idx ? null : idx))}
                  onMouseEnter={() => setHoveredIdx(idx)}
                  onMouseLeave={() => setHoveredIdx(null)}
                />
                {(idx % labelStride === 0 || idx === clickCoords.length - 1) && (
                  <text
                    x={c.x}
                    y={height - 2}
                    textAnchor='middle'
                    fontSize='11'
                    fill={axisLabelColor}
                  >
                    {formatShortDate(c.pt.date)}
                  </text>
                )}
              </g>
            )
          })}
        </svg>

        {activePoint && activeUnique && (
          <Box className='mt-2 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3.5 py-2 text-xs'>
            <span className='font-mono font-semibold text-[var(--text-ink)]'>
              {activePoint.pt.date}
            </span>
            <Box className='flex items-center gap-4 tabular-nums'>
              {showClicks && (
                <span className='font-medium text-[var(--badge-indigo-fg)]'>
                  {formatNumber(activePoint.pt.clicks)} clicks
                </span>
              )}
              {showUnique && (
                <span className='font-medium text-[var(--badge-sky-fg)]'>
                  {formatNumber(activeUnique.pt.unique_visitors)} unique visitors
                </span>
              )}
            </Box>
          </Box>
        )}
      </Box>
    </Box>
  )
}
