import { expect, test } from '@playwright/test'

test.describe('Google OAuth UI & Connected Settings E2E', () => {
  test('renders Continue with Google on Login/Register when enabled, handles OAuth error banner, and shows Connected Sign-In Methods in Settings', async ({
    page
  }) => {
    // Mock providers endpoint to simulate GOOGLE_CLIENT_ID configured
    await page.route('**/api/v1/auth/providers', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          success: true,
          message: 'ok',
          data: { google_enabled: true }
        })
      })
    })

    // 0. Home page (/) navbar & Alias & Schedule banner show Continue with Google
    await page.goto('/')
    await expect(page.getByTestId('navbar-google-oauth-button')).toContainText('Continue with Google')
    await page.getByRole('tab', { name: 'Alias & Schedule' }).click()
    await expect(page.getByTestId('home-alias-google-oauth-button')).toContainText(
      'Continue with Google'
    )

    // 1. Login page shows Continue with Google + error query alert
    await page.goto('/login?error=google_cancelled')
    await expect(
      page.getByText('Google sign-in was cancelled. You can try again or sign in with email.')
    ).toBeVisible()
    await expect(page.getByTestId('google-oauth-button')).toContainText('Continue with Google')

    // 2. Register page shows Sign up with Google
    await page.goto('/register')
    await expect(page.getByTestId('google-oauth-button')).toContainText('Sign up with Google')

    // 3. Register a standard account and verify Connected Sign-In Methods in Settings
    const email = `gauth_${Date.now()}@example.com`
    await page.getByLabel('Email Address').fill(email)
    await page.getByRole('textbox', { name: 'Password (10+ characters)' }).fill('SuperSecretPass123!')
    await page.getByRole('textbox', { name: 'Confirm Password' }).fill('SuperSecretPass123!')
    await page.getByRole('button', { name: 'Create Account' }).click()

    await page.waitForURL('**/dashboard')
    await page.goto('/dashboard/settings')
    await expect(page.getByText('Connected Sign-In Methods')).toBeVisible()
    await expect(page.getByText('Email Only')).toBeVisible()
    await expect(page.getByText('Password Set')).toBeVisible()
  })
})
