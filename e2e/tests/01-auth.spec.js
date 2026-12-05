import { expect, test } from '@playwright/test'
import { USERS, login, logout } from './helpers.js'

test.describe('Authentication and access control', () => {
  test('login page shows the form and demo account shortcuts', async ({ page }) => {
    await page.goto('/')
    await expect(page).toHaveURL(/\/login$/)
    await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
    for (const label of ['Patient', 'Doctor', 'Administrator']) {
      await expect(page.getByRole('button', { name: label, exact: true })).toBeVisible()
    }
  })

  test('wrong password shows an error and stays on login', async ({ page }) => {
    await page.goto('/login')
    await page.getByLabel('Email').fill(USERS.admin.email)
    await page.getByLabel('Password').fill('not-the-password')
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page.getByRole('alert')).toContainText('Incorrect email or password')
    await expect(page).toHaveURL(/\/login$/)
  })

  test('demo shortcut fills the form and signs the doctor in', async ({ page }) => {
    await page.goto('/login')
    await page.getByRole('button', { name: 'Doctor', exact: true }).click()
    await expect(page.getByLabel('Email')).toHaveValue(USERS.doctor.email)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page).toHaveURL(/\/doctor$/)
  })

  for (const role of ['patient', 'doctor', 'admin']) {
    test(`${role} lands on their own home page and can sign out`, async ({ page }) => {
      await login(page, role)
      await expect(page.getByText(USERS[role].name).first()).toBeVisible()
      await logout(page)
    })
  }

  test('roles cannot open each other\'s pages', async ({ page }) => {
    await login(page, 'patient')
    await page.goto('/admin/users')
    await expect(page).toHaveURL(/\/patient$/)
    await page.goto('/doctor/availability')
    await expect(page).toHaveURL(/\/patient$/)
  })

  test('signed-out users are sent to login and returned afterwards', async ({ page }) => {
    await page.goto('/admin/audit')
    await expect(page).toHaveURL(/\/login$/)
    await page.getByLabel('Email').fill(USERS.admin.email)
    await page.getByLabel('Password').fill(USERS.admin.password)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page).toHaveURL(/\/admin\/audit$/)
  })

  test('a new patient can register and is signed straight in', async ({ page }) => {
    const email = `e2e.patient.${Date.now()}@example.com`
    await page.goto('/register')
    await page.getByLabel('Full name').fill('Test Patient E2E')
    await page.getByLabel('Email').fill(email)
    await page.getByLabel('Phone').fill('+1 555 0100')
    await page.getByLabel('Password').fill('Patient@123')
    await page.getByRole('button', { name: 'Create account' }).click()
    await expect(page).toHaveURL(/\/patient$/)
    await expect(page.getByText('Test Patient E2E').first()).toBeVisible()
  })

  test('registering the same email twice is refused', async ({ page }) => {
    await page.goto('/register')
    await page.getByLabel('Full name').fill('Duplicate')
    await page.getByLabel('Email').fill(USERS.patient.email)
    await page.getByLabel('Password').fill('Patient@123')
    await page.getByRole('button', { name: 'Create account' }).click()
    await expect(page.getByRole('alert')).toBeVisible()
    await expect(page).toHaveURL(/\/register$/)
  })
})
