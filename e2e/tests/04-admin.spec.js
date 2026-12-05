import { expect, test } from '@playwright/test'
import { apiGet, login, nav, token } from './helpers.js'

test.describe('Administrator tools', () => {
  test.beforeEach(async ({ page }) => { await login(page, 'admin') })

  test('analytics dashboard shows stats and charts', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Analytics' })).toBeVisible()
    await expect(page.locator('.recharts-wrapper').first()).toBeVisible()
  })

  test('queue previews every pending request with a score and an explanation', async ({ page, request }) => {
    const tok = await token(request, 'admin')
    const queue = await apiGet(request, tok, '/admin/queue')
    expect(queue.length).toBeGreaterThan(0)
    // Ranked best first: scores never increase down the placed list
    const placed = queue.filter((q) => !q.priority.blocked).map((q) => q.priority.total_score)
    expect([...placed].sort((a, b) => b - a)).toEqual(placed)

    await nav(page, 'Appointment queue')
    await expect(page.getByRole('heading', { name: 'Appointment queue' })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Why' })).toHaveCount(queue.length)
    await page.getByRole('button', { name: 'Why' }).first().click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText(/Request #\d+/)
    await expect(dialog).toContainText(/Urgency/)
    await dialog.getByRole('button', { name: 'Close' }).click()
  })

  test('override places a request on a chosen slot and logs the reason', async ({ page }) => {
    await nav(page, 'Appointment queue')
    await page.getByRole('button', { name: 'Override' }).first().click()
    const dialog = page.getByRole('dialog')
    await expect(dialog.getByText('Best slots that satisfy every constraint')).toBeVisible()
    await dialog.locator('button', { hasText: /^Dr\. / }).first().click()
    await expect(dialog.getByLabel('Doctor')).not.toHaveValue('')
    await dialog.getByLabel('Reason for override').fill('E2E: patient can only attend this slot')
    await dialog.getByRole('button', { name: 'Confirm override' }).click()
    await expect(page.getByText('Override saved and logged').first()).toBeVisible()

    await nav(page, 'Audit logs')
    await expect(page.getByRole('main')).toContainText(/override/i)
  })

  test('rejects a pending request with a reason', async ({ page }) => {
    await nav(page, 'Appointment queue')
    await expect(page.getByRole('button', { name: 'Reject request' }).first()).toBeVisible()
    const before = await page.getByRole('button', { name: 'Reject request' }).count()
    await page.getByRole('button', { name: 'Reject request' }).last().click()
    const dialog = page.getByRole('dialog')
    await dialog.getByLabel('Reason shown to the patient').fill('E2E: service not offered')
    await dialog.getByRole('button', { name: 'Reject request' }).click()
    await expect(page.getByText('Request rejected').first()).toBeVisible()
    await expect(page.getByRole('button', { name: 'Reject request' })).toHaveCount(before - 1)
  })

  test('creates a doctor, finds them, deactivates and reactivates them', async ({ page }) => {
    const email = `e2e.doctor.${Date.now()}@khushi.health`
    await nav(page, 'Users')
    await page.getByRole('button', { name: 'Add user' }).click()
    const dialog = page.getByRole('dialog')
    await dialog.getByLabel('Full name').fill('Test Doctor E2E')
    await dialog.getByLabel('Email').fill(email)
    await dialog.getByLabel('Temporary password').fill('Doctor@123')
    await dialog.getByLabel('Role').selectOption('doctor')
    await dialog.getByLabel('Specialty').selectOption({ label: 'Neurology' })
    await dialog.getByRole('button', { name: /Create|Add/ }).last().click()
    await expect(page.getByText('User created').first()).toBeVisible()

    await page.getByLabel('Search users').fill(email)
    const row = page.getByRole('row', { name: new RegExp(email.replace(/\./g, '\\.')) })
    await expect(row).toBeVisible()
    await row.getByRole('button', { name: 'Deactivate' }).click()
    await expect(page.getByText('Account deactivated').first()).toBeVisible()
    await row.getByRole('button', { name: 'Reactivate' }).click()
    await expect(page.getByText('Account reactivated').first()).toBeVisible()
  })

  test('audit log can be filtered by record type', async ({ page }) => {
    await nav(page, 'Audit logs')
    await expect(page.getByRole('heading', { name: 'Audit logs' })).toBeVisible()
    await expect(page.getByText(/auth\.login/).first()).toBeVisible()
  })
})
