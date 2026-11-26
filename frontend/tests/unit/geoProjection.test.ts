import { describe, expect, it } from 'vitest'

import {
  clampViewport,
  projectNaturalEarth1,
  resolveBeaconCoordinates
} from '@menu/components/analytics/data/geoProjection'
import { COUNTRY_BY_ISO2 } from '@menu/components/analytics/data/worldMapData'

describe('geoProjection', () => {
  it('projects major cities onto expected regions of the 960x480 SVG canvas', () => {
    const london = projectNaturalEarth1(51.5074, -0.1278)
    expect(london).not.toBeNull()
    expect(london!.x).toBeGreaterThan(460)
    expect(london!.x).toBeLessThan(490)
    expect(london!.y).toBeGreaterThan(100)
    expect(london!.y).toBeLessThan(130)

    const tokyo = projectNaturalEarth1(35.6762, 139.6503)
    expect(tokyo).not.toBeNull()
    expect(tokyo!.x).toBeGreaterThan(795)
    expect(tokyo!.x).toBeLessThan(835)
    expect(tokyo!.y).toBeGreaterThan(135)
    expect(tokyo!.y).toBeLessThan(185)

    const nyc = projectNaturalEarth1(40.7128, -74.006)
    expect(nyc).not.toBeNull()
    expect(nyc!.x).toBeGreaterThan(280)
    expect(nyc!.x).toBeLessThan(325)
    expect(nyc!.y).toBeGreaterThan(130)
    expect(nyc!.y).toBeLessThan(170)

    const sydney = projectNaturalEarth1(-33.8688, 151.2093)
    expect(sydney).not.toBeNull()
    expect(sydney!.x).toBeGreaterThan(830)
    expect(sydney!.y).toBeGreaterThan(360)
  })

  it('rejects invalid or non-finite coordinates', () => {
    expect(projectNaturalEarth1(null, 10)).toBeNull()
    expect(projectNaturalEarth1(95, 10)).toBeNull()
    expect(projectNaturalEarth1(10, -185)).toBeNull()
    expect(projectNaturalEarth1(Number.NaN, 10)).toBeNull()
  })

  it('falls back to country centroid and applies golden-angle scatter for concurrent pins', () => {
    const jp = COUNTRY_BY_ISO2.JP
    const first = resolveBeaconCoordinates(null, null, jp, 0)
    const second = resolveBeaconCoordinates(null, null, jp, 1)
    const third = resolveBeaconCoordinates(null, null, jp, 2)

    expect(first).toEqual({ x: jp.cx, y: jp.cy, isExact: false })
    expect(second?.isExact).toBe(false)
    expect(second?.x).not.toBe(first?.x)
    expect(third?.x).not.toBe(second?.x)
  })

  it('clamps zoomed SVG viewports within 960x480 bounds', () => {
    const clamped = clampViewport({ x: -50, y: 400, w: 480, h: 240 })
    expect(clamped.x).toBe(0)
    expect(clamped.y).toBe(240)
    expect(clamped.w).toBe(480)
    expect(clamped.h).toBe(240)
  })
})
