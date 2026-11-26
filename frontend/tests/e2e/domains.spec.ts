import { execSync } from 'node:child_process'
import path from 'node:path'
import { expect, test } from '@playwright/test'

test.describe('Custom Domains & Branded Links E2E', () => {
  test('custom domain lifecycle, DNS instructions, branded link creation, and host fallbacks', async ({
    page,
    request
  }) => {
    // 1. Register a new user
    const userEmail = `dom_${Date.now()}@example.com`
    await page.goto('/register')
    await page.getByLabel('Email Address').fill(userEmail)
    await page.getByRole('textbox', { name: 'Password (10+ characters)' }).fill('SuperSecretPass123!')
    await page.getByRole('textbox', { name: 'Confirm Password' }).fill('SuperSecretPass123!')
    await page.getByRole('button', { name: 'Create Account' }).click()

    await page.waitForURL('**/dashboard')
    await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible()

    // 2. Navigate to Custom Domains view via sidebar
    const domainsNav = page.getByRole('link', { name: 'Custom Domains' })
    await expect(domainsNav).toBeVisible()
    await domainsNav.click()

    await page.waitForURL('**/dashboard/domains')
    await expect(page.getByRole('heading', { name: 'Custom Domains & Branded Links' })).toBeVisible()
    await expect(page.getByText('No custom domains yet')).toBeVisible()

    // 3. Register a new custom domain
    const timestamp = Date.now().toString().slice(-6)
    const domainName = `go.brand-${timestamp}.org`

    await page.getByRole('button', { name: 'Add Domain' }).first().click()
    await expect(page.getByRole('heading', { name: 'Add Custom Domain' })).toBeVisible()

    await page.getByLabel('Domain / Subdomain').fill(domainName)
    await page.getByLabel('Root Redirect URL (Optional)').fill('https://example.com/brand-home')
    await page.getByLabel('Custom 404 URL (Optional)').fill('https://example.com/brand-404')
    await page.getByRole('button', { name: 'Register Domain' }).click()

    // 4. DNS instructions dialog opens automatically
    await expect(
      page.getByText(`DNS Configuration: ${domainName}`)
    ).toBeVisible()
    await expect(page.getByText('Record 1: TXT Record')).toBeVisible()
    await expect(page.getByText('Record 2: CNAME Record')).toBeVisible()
    await expect(page.getByText(`_snippulse-verify.${domainName}`)).toBeVisible()
    await expect(page.getByText('cname.snippulse.local')).toBeVisible()

    // Close DNS dialog
    await page.getByRole('button', { name: 'Close', exact: true }).click()

    // 5. Verify domain appears in table with "Pending DNS" badge
    await expect(page.getByText(domainName, { exact: true })).toBeVisible()
    await expect(page.getByText('Pending DNS')).toBeVisible()

    // 6. Verify domain via backend helper script (simulating verified DNS in database)
    const backendDir = path.resolve(__dirname, '../../../backend')
    const verifyScript = `
import sys
sys.path.insert(0, "src")
import asyncio
from sqlalchemy import select
from core.database import init_db_pool, get_session_factory
from core.models import CustomDomain
from core.redis import init_redis_pool, get_redis, cache_delete_key
from apps.domains.helpers import custom_domain_cache_key

async def verify():
    init_db_pool()
    redis_client = await init_redis_pool()
    factory = get_session_factory()
    async with factory() as db:
        stmt = select(CustomDomain).where(CustomDomain.domain == "${domainName}")
        cd = (await db.execute(stmt)).scalar_one_or_none()
        if cd:
            cd.is_verified = True
            await db.commit()
    await cache_delete_key(redis_client, custom_domain_cache_key("${domainName}"))

asyncio.run(verify())
`
    execSync(`.venv/bin/python -c '${verifyScript}'`, { cwd: backendDir })

    // Reload page to refresh domain table
    await page.reload()
    await expect(page.getByText('Verified', { exact: true })).toBeVisible()

    // 7. Test Configure Fallbacks modal
    await page.getByRole('button', { name: 'Configure Fallbacks & Settings' }).click()
    await expect(
      page.getByRole('heading', { name: `Configure Domain: ${domainName}`, exact: true })
    ).toBeVisible()
    await page.getByRole('button', { name: 'Save Settings' }).click()
    await expect(page.getByText(`Domain ${domainName} settings updated.`)).toBeVisible()

    // 8. Create a branded link using the new domain in Dashboard
    await page.goto('/dashboard')
    await page.getByRole('button', { name: 'New Short Link' }).click()
    await expect(page.getByRole('heading', { name: 'Create Short Link' })).toBeVisible()

    // Select custom domain from dropdown
    await page.getByLabel('Domain').click()
    await page.getByRole('option', { name: domainName }).click()

    const brandedAlias = `launch-${timestamp}`
    await page.getByLabel('Destination URL').fill('https://example.com/launch-destination')
    await page.getByLabel('Custom Alias (optional)').fill(brandedAlias)
    await page.getByRole('button', { name: 'Create Link' }).click()

    // Verify branded short link appears in table
    await expect(page.getByText(`${domainName}/${brandedAlias}`).first()).toBeVisible()

    // 9. Edge host routing tests using Playwright APIRequestContext
    // A. Branded short link redirect
    const linkRedirect = await request.get(`/${brandedAlias}`, {
      headers: { 'x-forwarded-host': domainName },
      maxRedirects: 0
    })
    expect(linkRedirect.status()).toBe(302)
    expect(linkRedirect.headers()['location']).toBe('https://example.com/launch-destination')

    // B. Custom domain root redirect
    const rootRedirect = await request.get('/', {
      headers: { 'x-forwarded-host': domainName },
      maxRedirects: 0
    })
    expect(rootRedirect.status()).toBe(302)
    expect(rootRedirect.headers()['location']).toBe('https://example.com/brand-home')

    // C. Custom 404 fallback redirect
    const notFoundRedirect = await request.get('/nonexistent-slug-404', {
      headers: { 'x-forwarded-host': domainName },
      maxRedirects: 0
    })
    expect(notFoundRedirect.status()).toBe(302)
    expect(notFoundRedirect.headers()['location']).toBe('https://example.com/brand-404')

    // 10. Delete Custom Domain and verify attached links are archived
    await page.goto('/dashboard/domains')
    await page.getByRole('button', { name: 'Delete Domain' }).click()
    await expect(page.getByRole('heading', { name: 'Delete Custom Domain?' })).toBeVisible()
    await page.getByRole('button', { name: 'Delete Domain' }).last().click()

    await expect(page.getByText('No custom domains yet')).toBeVisible()

    // 11. Verify attached branded link no longer resolves
    const postDeleteRedirect = await request.get(`/${brandedAlias}`, {
      headers: { 'x-forwarded-host': domainName },
      maxRedirects: 0
    })
    // Now routes to unavailable page since domain and link are archived
    expect(postDeleteRedirect.status()).toBe(302)
    expect(postDeleteRedirect.headers()['location']).toContain('/link-unavailable')
  })
})
