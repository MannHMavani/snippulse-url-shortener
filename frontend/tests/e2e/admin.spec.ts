import { execSync } from 'node:child_process'
import path from 'node:path'
import { expect, test } from '@playwright/test'

test.describe('Admin & Abuse Moderation Dashboard E2E', () => {
  test('moderation access control, abuse triage, domain blocklist, and threat scanner', async ({
    page,
    request
  }) => {
    // 1. Regular user registration — Verify moderation link is NOT visible
    const regularEmail = `reg_${Date.now()}@example.com`
    await page.goto('/register')
    await page.getByLabel('Email Address').fill(regularEmail)
    await page.getByRole('textbox', { name: 'Password (10+ characters)' }).fill('SuperSecretPass123!')
    await page.getByRole('textbox', { name: 'Confirm Password' }).fill('SuperSecretPass123!')
    await page.getByRole('button', { name: 'Create Account' }).click()

    await page.waitForURL('**/dashboard')
    await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible()

    // Non-admin user must NOT see Moderation in sidebar navigation
    await expect(page.getByRole('link', { name: 'Moderation' })).toHaveCount(0)

    // Direct navigation to /dashboard/admin shows "Administrator Access Required"
    await page.goto('/dashboard/admin')
    await expect(page.getByText('Administrator Access Required')).toBeVisible()

    // 2. Promote user to administrator via backend CLI script
    const backendDir = path.resolve(__dirname, '../../../backend')
    execSync(`.venv/bin/python scripts/promote_admin.py ${regularEmail}`, { cwd: backendDir })

    // Reload page to refresh profile state
    await page.reload()
    await expect(page.getByRole('heading', { name: 'Abuse & Moderation Console' })).toBeVisible()

    // Moderation item now visible in sidebar
    await expect(page.getByRole('link', { name: 'Moderation' })).toBeVisible()

    // 3. Create a short link to report using a custom alias on Dashboard
    await page.goto('/dashboard')
    const phishAlias = `phish-${Date.now().toString().slice(-6)}`
    await page.getByRole('button', { name: 'New Short Link' }).click()
    await page.getByLabel('Destination URL').fill('https://example.com/e2e-phish-target')
    await page.getByLabel('Custom Alias (optional)').fill(phishAlias)
    await page.getByRole('button', { name: 'Create Link' }).click()
    await expect(page.getByText(`/${phishAlias}`).first()).toBeVisible()

    // Submit abuse report via /report page
    await page.goto('/report')
    await page.getByLabel('Short Code or Short URL').fill(phishAlias)
    await page.getByLabel('Reason').click()
    await page.getByRole('option', { name: /Phishing/i }).click()
    await page.getByLabel(/Additional Details/i).fill('Detected credential harvesting form.')
    await page.getByRole('button', { name: 'Submit Report' }).click()
    await expect(page.getByText(/abuse report has been recorded/i)).toBeVisible()

    // 4. Return to Moderation Dashboard and triage the report
    await page.goto('/dashboard/admin')
    await expect(page.getByRole('heading', { name: 'Abuse & Moderation Console' })).toBeVisible()

    // Verify report appears in Abuse Queue
    const shortCodeCell = page.getByRole('cell', { name: phishAlias }).first()
    await expect(shortCodeCell).toBeVisible()

    // Run inline threat scan
    const scanBtn = page.getByRole('button', { name: 'Scan Threat' }).first()
    await scanBtn.click()
    await expect(page.getByText('Clean').or(page.getByText(/Threat:/))).toBeVisible()

    // Click "Pause" to pause link and resolve report
    await page.getByRole('button', { name: 'Pause' }).first().click()
    await expect(page.getByRole('heading', { name: /Pause Short Link/i })).toBeVisible()
    await page.getByRole('button', { name: 'Confirm Action' }).click()

    // Switch to "Resolved" filter tab and verify report is marked Reviewed
    await page.getByRole('button', { name: 'Resolved' }).click()
    await expect(page.getByRole('cell', { name: phishAlias }).first()).toBeVisible()
    await expect(page.getByText('Reviewed').first()).toBeVisible()

    // Verify visiting the paused short link leads to Link Unavailable
    const targetRedirect = await page.goto(`/${phishAlias}`)
    expect(targetRedirect?.url()).toContain('link-unavailable')

    // 5. Test Domain Blocklist Tab
    await page.goto('/dashboard/admin')
    await page.getByRole('tab', { name: /Domain Blocklist/i }).click()

    const domainToBlock = 'example.org'
    await page.getByLabel('Domain Name').fill(domainToBlock)
    await page.getByLabel('Reason / Reference').fill('E2E automated block test')
    await page.getByRole('button', { name: 'Block Domain' }).click()

    // Verify success banner and domain listed in table
    await expect(page.getByText(`Domain "${domainToBlock}" added to blocklist`)).toBeVisible()
    await expect(page.getByRole('cell', { name: domainToBlock })).toBeVisible()

    // Verify attempting to shorten a link to this domain is rejected
    await page.goto('/')
    await page.getByLabel('Destination URL').fill(`https://${domainToBlock}/path`)
    await page.getByRole('button', { name: 'Shorten URL' }).click()
    await expect(page.getByText(/flagged as unsafe or malicious/i)).toBeVisible()

    // Clean up: Unblock domain
    await page.goto('/dashboard/admin')
    await page.getByRole('tab', { name: /Domain Blocklist/i }).click()
    await page.getByRole('button', { name: 'Unblock' }).first().click()
    await page.getByRole('button', { name: 'Confirm Unblock' }).click()
    await expect(page.getByText(/removed from blocklist/i)).toBeVisible()

    // 6. Test URL Threat Scanner Tab
    await page.goto('/dashboard/admin')
    await page.getByRole('tab', { name: 'URL Threat Scanner' }).click()

    // Scan static test malware domain
    await page.getByLabel('Full Destination URL').fill('https://malware.testing.google.test/sample')
    await page.getByRole('button', { name: 'Scan URL' }).click()
    await expect(page.getByText('VERDICT: THREAT DETECTED')).toBeVisible()
    await expect(page.getByText('MALWARE', { exact: true })).toBeVisible()

    // Scan clean destination URL
    await page.getByLabel('Full Destination URL').fill('https://example.com/safe-path')
    await page.getByRole('button', { name: 'Scan URL' }).click()
    await expect(page.getByText('VERDICT: CLEAN / SAFE')).toBeVisible()
  })
})
