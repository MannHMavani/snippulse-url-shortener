import { expect, test } from '@playwright/test'

test.describe('SnipPulse URL Shortener E2E', () => {
  test('anonymous shorten, dark mode persistence, inline QR, bulk ops, analytics, and API keys', async ({
    page
  }) => {
    // 1. Landing page renders Editorial hero, bundled SVG icons, and Dark Mode toggle persists across reload
    await page.goto('/')
    await expect(page.getByRole('heading', { name: /Shorten links with clarity/i })).toBeVisible()
    const iconCount = await page.locator('svg.iconify').count()
    expect(iconCount).toBeGreaterThanOrEqual(5)

    // Switch to Dark Mode and verify zero-flash cookie persistence on reload
    await page.getByTestId('theme-option-dark').click()
    await expect(page.locator('html')).toHaveClass(/dark/)
    await page.reload()
    await expect(page.locator('html')).toHaveClass(/dark/)

    // Switch to UTM Builder segmented tab and back to Quick Link
    await page.getByRole('tab', { name: 'UTM Builder' }).click()
    await expect(page.getByLabel('utm_source')).toBeVisible()
    await page.getByRole('tab', { name: 'Quick Link' }).click()

    await page.getByLabel('Destination URL').fill('https://example.com/e2e-guest')
    await page.getByRole('button', { name: 'Shorten URL' }).click()

    await expect(page.getByText('SHORTENED LINK READY')).toBeVisible()
    await expect(page.getByTestId('inline-qr-canvas')).toBeVisible()
    await expect(page.getByText('Recent Links on This Browser')).toBeVisible()

    // Verify QR Studio opens from Customize QR button
    await page.getByRole('button', { name: 'Customize QR' }).click()
    await expect(page.getByRole('heading', { name: 'QR Studio' })).toBeVisible()
    await page.getByRole('button', { name: 'Close' }).click()

    // 2. Register new account with split-screen UI & live strength meter, then claim guest link
    const uniqueEmail = `e2e_${Date.now()}@example.com`
    await page.goto('/register')
    await page.getByLabel('Email Address').fill(uniqueEmail)
    await page.getByRole('textbox', { name: 'Password (10+ characters)' }).fill('e2e-strong-passphrase-2026!')
    await expect(page.getByTestId('password-strength-meter')).toBeVisible()
    await page.getByRole('textbox', { name: 'Confirm Password' }).fill('e2e-strong-passphrase-2026!')
    await page.getByRole('button', { name: 'Create Account' }).click()

    await page.waitForURL('**/dashboard')
    await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible()

    // Ensure JWT is NOT stored in localStorage
    const lsKeys = await page.evaluate(() => Object.keys(window.localStorage))
    expect(lsKeys.join(',')).not.toContain('access_token')
    expect(lsKeys.join(',')).not.toContain('refresh_token')

    // Claim anonymous link created before signup
    const claimBtn = page.getByRole('button', { name: /Claim 1 Link/i })
    await expect(claimBtn).toBeVisible()
    await claimBtn.click()
    await expect(page.getByText('https://example.com/e2e-guest').first()).toBeVisible()

    // 3. Create custom alias with custom DateTimePickerField + verify 302 redirect
    const alias = `e2e-${Date.now().toString().slice(-6)}`
    await page.getByRole('button', { name: 'New Short Link' }).click()
    await page.getByLabel('Destination URL').fill('https://example.com/e2e-target')
    await page.getByLabel('Custom Alias (optional)').fill(alias)
    await page.getByRole('textbox', { name: 'Expires At (optional)' }).click()
    await page.getByRole('button', { name: '+7 Days' }).click()
    await page.getByRole('button', { name: 'Done' }).click()
    await page.getByRole('button', { name: 'Create Link' }).click()
    await expect(page.getByText(`/${alias}`).first()).toBeVisible()

    // Check 302 redirect via Playwright request API
    const redirRes = await page.request.get(`/${alias}`, { maxRedirects: 0 })
    expect(redirRes.status()).toBe(302)
    expect(redirRes.headers()['location']).toBe('https://example.com/e2e-target')

    // Create scheduled link via DateTimePickerField (+1h) and verify countdown page
    const scheduledAlias = `sched-${Date.now().toString().slice(-6)}`
    await page.getByRole('button', { name: 'New Short Link' }).click()
    await page.getByLabel('Destination URL').fill('https://example.com/scheduled-target')
    await page.getByLabel('Custom Alias (optional)').fill(scheduledAlias)
    await page.getByRole('textbox', { name: 'Starts At (optional)' }).click()
    await page.getByRole('button', { name: '+1h' }).click()
    await page.getByRole('button', { name: 'Done' }).click()
    await page.getByRole('button', { name: 'Create Link' }).click()
    await expect(page.getByText(`/${scheduledAlias}`).first()).toBeVisible()

    const schedRedir = await page.request.get(`/${scheduledAlias}`, { maxRedirects: 0 })
    expect(schedRedir.status()).toBe(302)
    const schedLocation = schedRedir.headers()['location']
    expect(schedLocation).toContain('reason=scheduled')
    expect(schedLocation).toContain('at=')

    const countdownPage = await page.context().newPage()
    await countdownPage.goto(schedLocation)
    await expect(countdownPage.getByTestId('scheduled-countdown')).toBeVisible()
    await expect(countdownPage.getByText(/Unlocks /i)).toBeVisible()
    await countdownPage.close()

    // Verify bulk select + Pause + Resume bar in Desktop Dashboard
    await page.getByRole('checkbox', { name: `Select ${alias}` }).check()
    await expect(page.getByTestId('bulk-action-bar')).toBeVisible()
    await page.getByTestId('bulk-action-bar').getByRole('button', { name: 'Pause' }).click()
    await expect(page.getByTestId('bulk-action-bar')).toBeHidden()
    const pausedRes = await page.request.get(`/${alias}`, { maxRedirects: 0 })
    expect(pausedRes.status()).toBe(302)
    expect(pausedRes.headers()['location']).toContain('reason=paused')

    await page.getByRole('checkbox', { name: `Select ${alias}` }).check()
    await page.getByTestId('bulk-action-bar').getByRole('button', { name: 'Resume' }).click()
    await expect(page.getByTestId('bulk-action-bar')).toBeHidden()
    const resumedRes = await page.request.get(`/${alias}`, { maxRedirects: 0 })
    expect(resumedRes.status()).toBe(302)
    expect(resumedRes.headers()['location']).toBe('https://example.com/e2e-target')

    // 3b. Custom Date Range filter on Dashboard Overview
    await page.getByTestId('custom-date-range-trigger').click()
    await page.getByRole('button', { name: 'Last 7d' }).click()
    await page.getByRole('button', { name: 'Apply Range' }).click()
    await expect(page.getByText('Period Clicks')).toBeVisible()

    // 3c. Live Click Stream + Interactive World Map (/dashboard/live)
    await page.locator('aside').getByText('Live Clicks').click()
    await page.waitForURL('**/dashboard/live')
    await expect(page.getByRole('heading', { name: 'Live Click Stream' })).toBeVisible()
    await expect(page.getByTestId('world-click-map')).toBeVisible()
    await expect(page.getByTestId('map-density-legend')).toBeVisible()
    await expect(page.locator('[data-country="JP"]')).toBeVisible()
    await expect(page.getByText('Live', { exact: true }).first()).toBeVisible()

    // Trigger real redirect with geo headers and assert live SVG beacon + callout + inspector
    const liveHit = await page.request.get(`/${alias}`, {
      headers: {
        'X-Country-Code': 'JP',
        'X-Geo-City': 'Tokyo',
        'X-Geo-Lat': '35.6762',
        'X-Geo-Lon': '139.6503'
      },
      maxRedirects: 0
    })
    expect(liveHit.status()).toBe(302)
    await expect(page.getByTestId('live-click-feed-list')).toContainText(`/${alias}`)
    await expect(page.getByTestId('live-click-feed-list')).toContainText('Tokyo, JP')

    const jpBeacon = page.getByTestId('map-beacon-JP').first()
    await expect(jpBeacon).toBeVisible()
    await expect(jpBeacon).toHaveAttribute('data-beacon-stage', 'hot')
    await expect(page.getByTestId('map-callout-JP').first()).toContainText('Tokyo, JP')

    // Click beacon to open inspector popover and highlight matching feed row
    await jpBeacon.click()
    await expect(page.getByTestId('beacon-inspector-card')).toContainText('Tokyo, Japan')
    await expect(page.locator('[data-highlighted="true"]')).toHaveCount(1)

    // Test region quick-zoom presets
    await page.getByRole('button', { name: 'APAC', exact: true }).click()
    await expect(page.getByRole('button', { name: 'Reset map zoom' })).toBeVisible()
    await page.getByRole('button', { name: 'World', exact: true }).click()

    // 4. Settings & Scoped API Key + persistent sidebar active state verification
    await page.goto('/dashboard/settings')
    await expect(page.getByRole('heading', { name: 'Security & API Keys' })).toBeVisible()
    await expect(page.locator('aside .Mui-selected')).toHaveCount(1)
    await expect(page.locator('aside .Mui-selected')).toContainText('Security & API Keys')

    await page.getByLabel('Key Name').fill('Playwright Key')
    await page.getByRole('button', { name: 'Generate API Key' }).click()
    await expect(page.getByText(/sp_live_/).first()).toBeVisible()

    // 5. Clicking Shorten Link and Report Abuse keeps sidebar visible with single active item
    await page.locator('aside').getByText('Shorten Link').click()
    await page.waitForURL('http://127.0.0.1:3000/')
    await expect(page.locator('aside .Mui-selected')).toHaveCount(1)
    await expect(page.locator('aside .Mui-selected')).toContainText('Shorten Link')

    await page.locator('aside').getByText('Report Abuse').click()
    await page.waitForURL('**/report')
    await expect(page.locator('aside .Mui-selected')).toHaveCount(1)
    await expect(page.locator('aside .Mui-selected')).toContainText('Report Abuse')

    // Assert Dark Mode surface & sidebar contrast match (#111110 canvas, #191917 paper, #F4F3EE text)
    await expect
      .poll(() =>
        page.evaluate(() => {
          const card = document.querySelector('.MuiCard-root') as HTMLElement | null
          const heading = document.querySelector('h5') as HTMLElement | null
          const navText = document.querySelector('aside .MuiListItemText-primary') as HTMLElement | null
          return {
            bodyBg: getComputedStyle(document.body).backgroundColor,
            cardBg: card ? getComputedStyle(card).backgroundColor : '',
            headingColor: heading ? getComputedStyle(heading).color : '',
            navTextColor: navText ? getComputedStyle(navText).color : ''
          }
        })
      )
      .toEqual({
        bodyBg: 'rgb(17, 17, 16)',
        cardBg: 'rgb(25, 25, 23)',
        headingColor: 'rgb(244, 243, 238)',
        navTextColor: 'rgb(244, 243, 238)'
      })

    // Switch back to Light Mode and verify matching light surfaces & dark ink text
    await page.getByTestId('theme-option-light').click()
    await expect(page.locator('html')).not.toHaveClass(/dark/)
    await expect
      .poll(() =>
        page.evaluate(() => {
          const card = document.querySelector('.MuiCard-root') as HTMLElement | null
          const heading = document.querySelector('h5') as HTMLElement | null
          const navText = document.querySelector('aside .MuiListItemText-primary') as HTMLElement | null
          return {
            bodyBg: getComputedStyle(document.body).backgroundColor,
            cardBg: card ? getComputedStyle(card).backgroundColor : '',
            headingColor: heading ? getComputedStyle(heading).color : '',
            navTextColor: navText ? getComputedStyle(navText).color : ''
          }
        })
      )
      .toEqual({
        bodyBg: 'rgb(250, 249, 246)',
        cardBg: 'rgb(255, 255, 255)',
        headingColor: 'rgb(20, 20, 19)',
        navTextColor: 'rgb(20, 20, 19)'
      })
  })
})
