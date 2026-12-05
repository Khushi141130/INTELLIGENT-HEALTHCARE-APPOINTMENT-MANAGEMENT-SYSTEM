import { expect, test } from '@playwright/test'
import { login, nav, nextWeekday } from './helpers.js'

test.describe('Doctor tools', () => {
  test.beforeEach(async ({ page }) => { await login(page, 'doctor') })

  test('dashboard, appointments and weekly schedule render', async ({ page }) => {
    await expect(page.getByRole('main')).toBeVisible()
    await nav(page, 'Appointments')
    await expect(page.getByRole('heading', { name: 'Assigned appointments' })).toBeVisible()
    await nav(page, 'Schedule')
    await expect(page).toHaveURL(/\/doctor\/schedule$/)
    await expect(page.getByRole('main')).toBeVisible()
  })

  test('adds a one-off availability block, pauses it, then removes it', async ({ page }) => {
    await nav(page, 'Availability')
    await expect(page.getByRole('heading', { name: 'Manage availability' })).toBeVisible()
    const rows = page.getByRole('button', { name: 'Remove block' })
    await expect(rows.first()).toBeVisible()
    const before = await rows.count()

    await page.getByLabel('Repeats').selectOption('date')
    await page.getByLabel('Date', { exact: true }).fill(nextWeekday(10))
    await page.getByLabel('From', { exact: true }).fill('18:00')
    await page.getByLabel('To', { exact: true }).fill('20:00')
    await page.getByRole('button', { name: 'Add hours' }).click()
    await expect(page.getByText('Availability added').first()).toBeVisible()
    await expect(rows).toHaveCount(before + 1)

    // Pause the new block (switches are listed in the same order as rows; the new one is last by date)
    const switches = page.getByRole('switch')
    const target = switches.last()
    const was = await target.getAttribute('aria-checked')
    await target.click()
    await expect(target).toHaveAttribute('aria-checked', was === 'true' ? 'false' : 'true')

    await rows.last().click()
    await expect(page.getByText('Block removed').first()).toBeVisible()
    await expect(rows).toHaveCount(before)
  })

  test('rejects an availability block that ends before it starts', async ({ page }) => {
    await nav(page, 'Availability')
    await page.getByLabel('Repeats').selectOption('weekly')
    await page.getByLabel('Weekday').selectOption({ label: 'Saturday' })
    await page.getByLabel('From', { exact: true }).fill('12:00')
    await page.getByLabel('To', { exact: true }).fill('10:00')
    await page.getByRole('button', { name: 'Add hours' }).click()
    await expect(page.getByText(/end|after|before/i).first()).toBeVisible()
  })

  test('marks a confirmed appointment as completed', async ({ page }) => {
    await nav(page, 'Appointments')
    // Seed data gives Dr. Mehta several upcoming confirmed visits
    const complete = page.getByRole('button', { name: 'Complete' })
    await expect(complete.first()).toBeVisible()
    const n = await complete.count()
    await complete.first().click()
    await expect(page.getByText('Marked as completed').first()).toBeVisible()
    await expect(complete).toHaveCount(n - 1)
  })
})
