import { expect } from '@playwright/test'

export const API = 'http://127.0.0.1:8100/api'

// Seeded demo accounts (backend/app/seed.py). Local test values only.
export const USERS = {
  admin: { email: 'admin@khushi.health', password: 'Admin@123', name: 'Nisha Reddy', home: '/admin' },
  doctor: { email: 'aarav.mehta@khushi.health', password: 'Doctor@123', name: 'Aarav Mehta', home: '/doctor' },
  doctor2: { email: 'priya.nair@khushi.health', password: 'Doctor@123', name: 'Priya Nair', home: '/doctor' },
  patient: { email: 'patient@khushi.health', password: 'Patient@123', name: 'Ananya Verma', home: '/patient' },
}

/** Sign in through the real login form and wait for the role's home page. */
export async function login(page, who) {
  const u = typeof who === 'string' ? USERS[who] : who
  await page.goto('/login')
  await page.getByLabel('Email').fill(u.email)
  await page.getByLabel('Password').fill(u.password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(new RegExp(`${u.home}$`))
  await expect(page.getByRole('main')).toBeVisible()
}

export async function logout(page) {
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page).toHaveURL(/\/login$/)
}

/** Navigate with the sidebar, the way a user would. */
export async function nav(page, label) {
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: label, exact: true }).click()
}

export async function expectToast(page, text) {
  await expect(page.getByText(text, { exact: false }).first()).toBeVisible()
}

/** API token for set-up and assertions that do not need the UI. */
export async function token(request, who) {
  const u = USERS[who]
  const res = await request.post(`${API}/auth/login`, { data: { email: u.email, password: u.password } })
  expect(res.ok()).toBeTruthy()
  const body = await res.json()
  return body.access_token || body.token
}

export async function apiGet(request, tok, path) {
  const res = await request.get(`${API}${path}`, { headers: { Authorization: `Bearer ${tok}` } })
  expect(res.ok(), `${path} -> ${res.status()}`).toBeTruthy()
  return res.json()
}

/** Next weekday (Mon-Fri) at least `ahead` days from today, as YYYY-MM-DD. */
export function nextWeekday(ahead = 1) {
  const d = new Date()
  d.setDate(d.getDate() + ahead)
  while (d.getDay() === 0 || d.getDay() === 6) d.setDate(d.getDate() + 1)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}
