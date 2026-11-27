import { execSync } from 'node:child_process'
import path from 'node:path'

import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

const VIEWPORTS = [
  { name: 'mobile', width: 375, height: 812 },
  { name: 'tablet', width: 768, height: 1024 },
  { name: 'desktop', width: 1440, height: 900 }
] as const

async function assertNoHorizontalOverflow(page: Page, contextLabel: string) {
  const metrics = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth
  }))
  expect(
    metrics.scrollWidth,
    `${contextLabel}: scrollWidth (${metrics.scrollWidth}) exceeded innerWidth (${metrics.innerWidth})`
  ).toBeLessThanOrEqual(metrics.innerWidth)
}

test.describe('Responsive UI Layout & Viewport Audit', () => {
  test('public and auth routes have zero horizontal overflow across mobile, tablet, and desktop', async ({
    page
  }) => {
    const publicRoutes = ['/', '/login', '/register', '/report', '/link-unavailable']

    for (const vp of VIEWPORTS) {
      await page.setViewportSize({ width: vp.width, height: vp.height })

      for (const route of publicRoutes) {
        await page.goto(route)
        await page.waitForLoadState('networkidle')
        await assertNoHorizontalOverflow(page, `${vp.name} ${route}`)
      }

      // On mobile (375px), hamburger opens the standalone Navbar drawer with Sign in / Create Account
      if (vp.name === 'mobile') {
        await page.goto('/')
        const menuBtn = page.getByRole('button', { name: 'Open navigation menu' })
        await expect(menuBtn).toBeVisible()
        await menuBtn.click()
        await expect(page.getByRole('link', { name: 'Create Account' })).toBeVisible()
        await page.keyboard.press('Escape')
      }
    }
  })

  test('authenticated dashboard, tables/cards, modals, date popovers, and world map adapt cleanly across viewports', async ({
    page
  }) => {
    const email = `resp_${Date.now()}@example.com`

    // Register & create a link + API key + custom domain so tables & cards render real rows
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/register')
    await page.getByLabel('Email Address').fill(email)
    await page.getByRole('textbox', { name: 'Password (10+ characters)' }).fill('ResponsivePass123!')
    await page.getByRole('textbox', { name: 'Confirm Password' }).fill('ResponsivePass123!')
    await page.getByRole('button', { name: 'Create Account' }).click()
    await page.waitForURL('**/dashboard')

    // Promote user to admin so /dashboard/admin is also tested
    const backendDir = path.resolve(__dirname, '../../../backend')
    execSync(`.venv/bin/python scripts/promote_admin.py ${email}`, { cwd: backendDir })

    // Create a short link
    await page.getByRole('button', { name: 'New Short Link' }).click()
    await page.getByLabel('Destination URL').fill('https://example.com/responsive-check')
    await page.getByRole('button', { name: 'Create Link' }).click()
    await expect(page.getByText('Short link created.')).toBeVisible()

    // Create an API key in Settings
    await page.goto('/dashboard/settings')
    await page.getByLabel('Key Name').fill('Mobile Check Key')
    await page.getByRole('button', { name: 'Generate API Key' }).click()
    await expect(page.getByText('Copy this key now', { exact: false })).toBeVisible()

    const dashboardRoutes = [
      '/dashboard',
      '/dashboard/live',
      '/dashboard/campaigns',
      '/dashboard/domains',
      '/dashboard/settings',
      '/dashboard/admin'
    ]

    for (const vp of VIEWPORTS) {
      await page.setViewportSize({ width: vp.width, height: vp.height })

      for (const route of dashboardRoutes) {
        await page.goto(route)
        await page.waitForLoadState('networkidle')
        await assertNoHorizontalOverflow(page, `${vp.name} ${route}`)
      }

      // Check drawer vs permanent sidebar breakpoint alignment (md = 900px)
      await page.goto('/dashboard')
      const menuBtn = page.getByRole('button', { name: 'Open navigation menu' })
      if (vp.width < 900) {
        await expect(menuBtn).toBeVisible()
        // Mobile cards visible, desktop table hidden
        await expect(page.locator('table')).toBeHidden()
      } else {
        await expect(menuBtn).toBeHidden()
        await expect(page.locator('table')).toBeVisible()
      }

      // Settings API keys: card visible < 900px, table visible >= 900px
      await page.goto('/dashboard/settings')
      if (vp.width < 900) {
        await expect(page.locator('[data-testid^="api-key-card-"]').first()).toBeVisible()
        await expect(page.locator('table')).toBeHidden()
      } else {
        await expect(page.locator('table')).toBeVisible()
      }
    }

    // Desktop/laptop 1024px table container should not clip or horizontally scroll the Actions column
    await page.setViewportSize({ width: 1024, height: 768 })
    await page.goto('/dashboard')
    await page.waitForLoadState('networkidle')
    const tableWrap = page.locator('.MuiTableContainer-root').first()
    await expect(tableWrap).toBeVisible()
    const tableOverflow = await tableWrap.evaluate(el => ({
      scrollWidth: el.scrollWidth,
      clientWidth: el.clientWidth
    }))
    expect(tableOverflow.scrollWidth).toBeLessThanOrEqual(tableOverflow.clientWidth)

    // Mobile-specific modal, popover, and WorldClickMap checks at 375x812
    await page.setViewportSize({ width: 375, height: 812 })

    // CreateEditLinkModal should render fullScreen on xs and fit cleanly
    await page.goto('/dashboard')
    await page.getByRole('button', { name: 'New Short Link' }).click()
    const dialogPaper = page.locator('.MuiDialog-paper')
    await expect(dialogPaper).toBeVisible()
    const dialogBox = await dialogPaper.boundingBox()
    expect(dialogBox?.width).toBeGreaterThanOrEqual(370)
    await page.getByRole('button', { name: 'Cancel' }).click()

    // DateRangeFilterBar custom popover should stay inside 375px width
    await page.goto('/dashboard/campaigns')
    await page.getByTestId('custom-date-range-trigger').click()
    const popoverPaper = page.locator('.MuiPopover-paper')
    await expect(popoverPaper).toBeVisible()
    const popBox = await popoverPaper.boundingBox()
    expect((popBox?.x ?? 0) + (popBox?.width ?? 0)).toBeLessThanOrEqual(375)
    await page.keyboard.press('Escape')

    // WorldClickMap region buttons & container stay bounded
    await page.goto('/dashboard/live')
    await expect(page.getByTestId('world-click-map')).toBeVisible()
    await assertNoHorizontalOverflow(page, 'mobile /dashboard/live after map load')
  })
})
