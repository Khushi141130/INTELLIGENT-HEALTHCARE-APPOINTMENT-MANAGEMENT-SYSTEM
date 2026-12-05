import { expect, test } from '@playwright/test'
import { login, nav, nextWeekday } from './helpers.js'

test.describe('Patient journey', () => {
  test.beforeEach(async ({ page }) => { await login(page, 'patient') })

  test('dashboard loads', async ({ page }) => {
    await expect(page.getByRole('main')).toContainText(/appointment|request/i)
  })

  test('booking form blocks a window shorter than the visit', async ({ page }) => {
    await nav(page, 'Book appointment')
    await page.getByLabel('Appointment length').selectOption('90')
    await page.getByLabel('Earliest start').fill('09:00')
    await page.getByLabel('Latest finish').fill('10:00')
    await expect(page.getByRole('alert')).toContainText('shorter than the appointment duration')
    await expect(page.getByRole('button', { name: 'Submit request' })).toBeDisabled()
  })

  test('books an urgent dermatology visit and tracks it', async ({ page }) => {
    await nav(page, 'Book appointment')
    await page.getByLabel('Specialty').selectOption({ label: 'Dermatology' })
    await page.getByLabel('Appointment length').selectOption('30')
    await page.getByLabel('Preferred date').fill(nextWeekday(2))
    await page.getByLabel('Earliest start').fill('09:00')
    await page.getByLabel('Latest finish').fill('13:00')
    await page.getByLabel('If that day is full, I can go up to').selectOption('3')
    await page.getByRole('radio', { name: /Urgent/ }).check()
    await page.getByLabel('Reason for visit').fill('E2E: spreading rash with itching')
    await page.getByRole('button', { name: 'Submit request' }).click()

    await expect(page.getByRole('heading', { name: 'Request received' })).toBeVisible()
    await page.getByRole('link', { name: 'Track my appointment' }).click()
    await expect(page).toHaveURL(/\/patient\/appointments$/)
    await expect(page.getByRole('heading', { name: 'Dermatology' }).first()).toBeVisible()
    await expect(page.getByText(/In the queue for/).first()).toBeVisible()
  })

  test('books then cancels a request', async ({ page }) => {
    await nav(page, 'Book appointment')
    await page.getByLabel('Specialty').selectOption({ label: 'Orthopedics' })
    await page.getByLabel('Preferred date').fill(nextWeekday(3))
    await page.getByLabel('Reason for visit').fill('E2E: to be cancelled')
    await page.getByRole('button', { name: 'Submit request' }).click()
    await expect(page.getByRole('heading', { name: 'Request received' })).toBeVisible()
    await page.getByRole('link', { name: 'Track my appointment' }).click()

    await expect(page.getByRole('button', { name: 'Cancel request' }).first()).toBeVisible()
    const before = await page.getByRole('button', { name: 'Cancel request' }).count()
    await page.getByRole('button', { name: 'Cancel request' }).first().click()
    const dialog = page.getByRole('dialog')
    await dialog.getByLabel('Reason').fill('E2E: plans changed')
    await dialog.getByRole('button', { name: 'Cancel request' }).click()
    await expect(page.getByText('Request cancelled').first()).toBeVisible()
    await expect(page.getByRole('button', { name: 'Cancel request' })).toHaveCount(before - 1)
  })

  test('recommendations page loads', async ({ page }) => {
    await nav(page, 'Recommendations')
    await expect(page).toHaveURL(/\/patient\/recommendations$/)
    await expect(page.getByRole('main')).toBeVisible()
  })
})
