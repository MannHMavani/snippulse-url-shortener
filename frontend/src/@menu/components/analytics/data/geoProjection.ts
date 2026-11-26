import { WORLD_MAP_HEIGHT, WORLD_MAP_WIDTH } from '@menu/components/analytics/data/worldMapData'
import type { WorldCountryFeature } from '@menu/components/analytics/data/worldMapData'

const DEG_TO_RAD = Math.PI / 180

// Calibrated to Natural Earth 110m paths in worldMapData.ts (960x480 canvas)
const PROJECTION_SCALE = 171.7
const PROJECTION_TX = 480.0
const PROJECTION_TY = 274.8

export interface SvgViewport {
  x: number
  y: number
  w: number
  h: number
}

export interface MapRegionPreset {
  id: 'world' | 'americas' | 'europe' | 'apac'
  label: string
  viewport: SvgViewport
}

export const DEFAULT_MAP_VIEWPORT: SvgViewport = {
  x: 0,
  y: 0,
  w: WORLD_MAP_WIDTH,
  h: WORLD_MAP_HEIGHT
}

export const MAP_REGION_PRESETS: MapRegionPreset[] = [
  { id: 'world', label: 'World', viewport: DEFAULT_MAP_VIEWPORT },
  { id: 'americas', label: 'Americas', viewport: { x: 40, y: 50, w: 600, h: 300 } },
  { id: 'europe', label: 'Europe', viewport: { x: 410, y: 55, w: 240, h: 120 } },
  { id: 'apac', label: 'APAC', viewport: { x: 540, y: 130, w: 420, h: 210 } }
]

/**
 * Project WGS84 (latitude, longitude) into the 960x480 Natural Earth 1 SVG space.
 */
export function projectNaturalEarth1(
  latitude: number | null | undefined,
  longitude: number | null | undefined
): { x: number; y: number } | null {
  if (
    latitude == null ||
    longitude == null ||
    !Number.isFinite(latitude) ||
    !Number.isFinite(longitude) ||
    latitude < -90 ||
    latitude > 90 ||
    longitude < -180 ||
    longitude > 180
  ) {
    return null
  }

  const phi = latitude * DEG_TO_RAD
  const lam = longitude * DEG_TO_RAD
  const phi2 = phi * phi
  const phi4 = phi2 * phi2

  const nx =
    lam *
    (0.8707 -
      0.131979 * phi2 -
      0.013791 * phi4 +
      phi4 * phi2 * (0.003971 * phi2 - 0.001529 * phi4))
  const ny =
    phi *
    (1.007226 + phi2 * (0.015085 + phi4 * (-0.044475 + 0.028874 * phi2 - 0.005916 * phi4)))

  const x = Math.max(4, Math.min(WORLD_MAP_WIDTH - 4, PROJECTION_TX + PROJECTION_SCALE * nx))
  const y = Math.max(4, Math.min(WORLD_MAP_HEIGHT - 4, PROJECTION_TY - PROJECTION_SCALE * ny))
  return { x: Number(x.toFixed(2)), y: Number(y.toFixed(2)) }
}

/**
 * Resolve SVG (x, y) for a beacon: uses exact projected coordinates when available,
 * otherwise applies deterministic golden-angle scatter around the country centroid.
 */
export function resolveBeaconCoordinates(
  latitude: number | null | undefined,
  longitude: number | null | undefined,
  feature: WorldCountryFeature | undefined,
  slotIndex: number
): { x: number; y: number; isExact: boolean } | null {
  const projected = projectNaturalEarth1(latitude, longitude)
  if (projected) {
    return { ...projected, isExact: true }
  }
  if (!feature) return null

  if (slotIndex === 0) {
    return { x: feature.cx, y: feature.cy, isExact: false }
  }

  // Golden-angle spiral offset (radius 3px..13px) so concurrent clicks do not stack
  const angle = slotIndex * 2.399963
  const radius = Math.min(13, 3.2 + Math.sqrt(slotIndex) * 2.6)
  return {
    x: Number((feature.cx + Math.cos(angle) * radius).toFixed(2)),
    y: Number((feature.cy + Math.sin(angle) * radius).toFixed(2)),
    isExact: false
  }
}

export function clampViewport(vp: SvgViewport): SvgViewport {
  const w = Math.max(WORLD_MAP_WIDTH / 4, Math.min(WORLD_MAP_WIDTH, vp.w))
  const h = w * (WORLD_MAP_HEIGHT / WORLD_MAP_WIDTH)
  const x = Math.max(0, Math.min(WORLD_MAP_WIDTH - w, vp.x))
  const y = Math.max(0, Math.min(WORLD_MAP_HEIGHT - h, vp.y))
  return { x, y, w, h }
}
