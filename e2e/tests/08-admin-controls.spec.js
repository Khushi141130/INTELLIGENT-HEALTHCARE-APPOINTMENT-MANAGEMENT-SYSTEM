// Administrator controls and session checks:
//   R1  scoring weights are an administrator setting, every change is audited, and every
//       recommendation stores the weights and engine version that produced it
//   R2  capacity report: blocking reasons grouped by specialty
//   R3  tests the report listed as missing: the urgency change (R29), token expiry, dark mode (R37)
// Runs after 07-dataset, on the test database only.
import crypto from 'node:crypto'
import { expect, test } from '@playwright/test'
import { API, apiGet, login, nav, nextWeekday, token } from './helpers.js'

test.describe.configure({ mode: 'serial' })

const auth = (t) => ({ Authorization: `Bearer ${t}` })
const E2E_SECRET = 'e2e-only-secret' // SECRET_KEY of the test API (playwright.config.js)
const DEFAULT = { urgency: 0.5, waiting: 0.3, availability: 0.2 }

/** Sign a JWT with the test API's secret, the way security.create_access_token does. */
function signToken(payload) {
  const part = (o) => Buffer.from(JSON.stringify(o)).toString('base64url')
  const head = part({ alg: 'HS256', typ: 'JWT' })
  const body = part(payload)
  const sig = crypto.createHmac('sha256', E2E_SECRET).update(`${head}.${body}`).digest('base64url')
  return `${head}.${body}.${sig}`
}

async function specialtyId(request, tok, name) {
  const specs = await apiGet(request, tok, '/specialties')
  return specs.find((s) => s.name === name).id
}

/** A wide, easy-to-place request from the built-in patient. Returns the request id. */
async function bookRequest(request, { urgency = 'medium', ahead = 7 } = {}) {
  const p = await token(request, 'patient')
  const res = await request.post(`${API}/patient/requests`, {
    headers: auth(p),
    data: {
      specialty_id: await specialtyId(request, p, 'General Medicine'), preferred_date: nextWeekday(ahead),
      window_start: '09:00', window_end: '17:00', duration_minutes: 15, urgency, flexibility_days: 5,
      reason: 'E2E admin controls check',
    },
  })
  expect(res.status(), await res.text()).toBe(201)
  return (await res.json()).id
}

async function setWeights(request, tok, w, reason) {
  return request.put(`${API}/admin/settings/scheduler`, { headers: auth(tok), data: { ...w, reason } })
}

test.describe('R29: administrator changes a request\'s urgency', () => {
  test('the queue dropdown changes urgency, re-scores the request and is audited', async ({ page, request }) => {
    const id = await bookRequest(request, { urgency: 'medium', ahead: 30 })
    const admin = await token(request, 'admin')

    await login(page, 'admin')
    await nav(page, 'Appointment queue')
    const select = page.getByLabel(`Urgency for request ${id}`)
    await expect(select).toHaveValue('medium')
    const saved = page.waitForResponse((r) => r.url().includes(`/admin/requests/${id}/urgency`) && r.request().method() === 'PATCH')
    await select.selectOption('critical')
    expect((await saved).status()).toBe(200)
    await expect(page.getByLabel(`Urgency for request ${id}`)).toHaveValue('critical')

    const queue = await apiGet(request, admin, '/admin/queue')
    const item = queue.find((q) => q.id === id)
    expect(item.urgency).toBe('critical')
    expect(item.priority.urgency_score).toBe(100)

    const audit = await apiGet(request, admin, '/admin/audit-logs?action=request.urgency')
    const entry = audit.items.find((a) => a.entity_id === id)
    expect(entry.details).toEqual({ from: 'medium', to: 'critical' })
    expect(entry.actor_role).toBe('admin')
  })

  test('urgency is refused once a request is no longer pending (409) and for non-admins (403)', async ({ request }) => {
    const id = await bookRequest(request, { ahead: 30 })
    const p = await token(request, 'patient')
    const admin = await token(request, 'admin')
    expect((await request.patch(`${API}/admin/requests/${id}/urgency`, { headers: auth(p), data: { urgency: 'high' } })).status()).toBe(403)
    expect((await request.post(`${API}/patient/requests/${id}/cancel`, { headers: auth(p), data: {} })).ok()).toBeTruthy()
    expect((await request.patch(`${API}/admin/requests/${id}/urgency`, { headers: auth(admin), data: { urgency: 'high' } })).status()).toBe(409)
  })
})

test.describe('Token expiry', () => {
  test('a correctly signed but expired token is refused (401)', async ({ request }) => {
    const me = await apiGet(request, await token(request, 'admin'), '/auth/me')
    const now = Math.floor(Date.now() / 1000)
    // Control: the same signing with a future expiry is accepted, so the 401 below is the expiry.
    const fresh = signToken({ sub: String(me.id), role: 'admin', exp: now + 600 })
    expect((await request.get(`${API}/auth/me`, { headers: auth(fresh) })).status()).toBe(200)

    const expired = signToken({ sub: String(me.id), role: 'admin', exp: now - 60 })
    const res = await request.get(`${API}/admin/queue`, { headers: auth(expired) })
    expect(res.status()).toBe(401)
    expect((await res.json()).detail).toMatch(/expired/i)
  })

  test('the app sends a user with an expired session back to sign-in', async ({ page, request }) => {
    const me = await apiGet(request, await token(request, 'admin'), '/auth/me')
    const expired = signToken({ sub: String(me.id), role: 'admin', exp: Math.floor(Date.now() / 1000) - 60 })
    await page.goto('/login')
    await page.evaluate((t) => localStorage.setItem('khushi_token', t), expired)
    await page.goto('/admin')
    await expect(page).toHaveURL(/\/login$/)
    expect(await page.evaluate(() => localStorage.getItem('khushi_token'))).toBeNull()
  })
})

test.describe('R37: dark mode', () => {
  test('the theme toggles, changes the colors, and persists across reloads and sign-in', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'light' })
    await page.goto('/login')
    await page.evaluate(() => localStorage.removeItem('khushi_theme'))
    await page.reload()
    const html = page.locator('html')
    const heading = page.getByRole('heading', { name: 'Sign in' })
    await expect(html).not.toHaveClass(/\bdark\b/)
    const lightColor = await heading.evaluate((el) => getComputedStyle(el).color)

    await page.getByRole('button', { name: 'Switch to dark mode' }).click()
    await expect(html).toHaveClass(/\bdark\b/)
    expect(await heading.evaluate((el) => getComputedStyle(el).color)).not.toBe(lightColor)
    expect(await page.evaluate(() => localStorage.getItem('khushi_theme'))).toBe('dark')

    await page.reload()
    await expect(html).toHaveClass(/\bdark\b/)
    await login(page, 'patient')
    await expect(html).toHaveClass(/\bdark\b/)
    await page.getByRole('button', { name: 'Switch to light mode' }).click()
    await expect(html).not.toHaveClass(/\bdark\b/)
    await page.reload()
    await expect(html).not.toHaveClass(/\bdark\b/)
    expect(await page.evaluate(() => localStorage.getItem('khushi_theme'))).toBe('light')
  })
})

test.describe('R1: scoring weights as an audited administrator setting', () => {
  test.afterAll(async ({ request }) => {
    // leave the test database on the default weights
    const admin = await token(request, 'admin')
    const s = await apiGet(request, admin, '/admin/settings/scheduler')
    if (s.weights.urgency !== DEFAULT.urgency || s.weights.waiting !== DEFAULT.waiting) {
      await setWeights(request, admin, DEFAULT, 'E2E: restore the default weights')
    }
  })

  test('the API validates weights and only administrators may change them', async ({ request }) => {
    const admin = await token(request, 'admin')
    const doctor = await token(request, 'doctor')
    expect((await apiGet(request, admin, '/admin/settings/scheduler')).weights).toEqual(DEFAULT)
    expect((await request.get(`${API}/admin/settings/scheduler`, { headers: auth(doctor) })).status()).toBe(403)
    expect((await setWeights(request, doctor, { urgency: 0.6, waiting: 0.2, availability: 0.2 }, 'not allowed')).status()).toBe(403)
    expect((await setWeights(request, admin, { urgency: 0.6, waiting: 0.3, availability: 0.2 }, 'sums to 1.1')).status()).toBe(422)
    expect((await setWeights(request, admin, { urgency: 1.2, waiting: -0.1, availability: -0.1 }, 'out of range')).status()).toBe(422)
    expect((await setWeights(request, admin, { urgency: 0.6, waiting: 0.2, availability: 0.2 }, 'no')).status()).toBe(422)
    expect((await setWeights(request, admin, DEFAULT, 'already the current weights')).status()).toBe(409)
  })

  test('an administrator changes the weights on the settings page and the change is logged', async ({ page, request }) => {
    await login(page, 'admin')
    await nav(page, 'Scheduler settings')
    await expect(page.getByRole('heading', { name: 'Scheduler settings' })).toBeVisible()
    await expect(page.getByLabel('Urgency weight')).toHaveValue('0.5')

    await page.getByRole('button', { name: /Urgency-heavy/ }).click()
    await expect(page.getByLabel('Urgency weight')).toHaveValue('0.7')
    // Sensitivity result for 0.7 / 0.2 / 0.1 (Table 14)
    const results = page.getByLabel('Sensitivity results')
    await expect(results).toContainText('94.0%')
    await expect(results).toContainText('No invalid placement in 30 runs')

    const save = page.getByRole('button', { name: 'Save weights' })
    await expect(save).toBeDisabled() // a reason is required
    await page.getByLabel('Reason for the change').fill('E2E: favor urgent requests this week')
    await save.click()
    await expect(page.getByText('Weights saved and logged').first()).toBeVisible()
    await expect(page.getByText('Now: 0.70 / 0.20 / 0.10')).toBeVisible()
    await expect(page.getByRole('row', { name: /E2E: favor urgent requests this week/ })).toContainText('0.50 / 0.30 / 0.20')

    const admin = await token(request, 'admin')
    const audit = await apiGet(request, admin, '/admin/audit-logs?action=settings.weights')
    const entry = audit.items[0]
    expect(entry.details.from).toEqual(DEFAULT)
    expect(entry.details.to).toEqual({ urgency: 0.7, waiting: 0.2, availability: 0.1 })
    expect(entry.details.reason).toBe('E2E: favor urgent requests this week')
    expect(entry.details.algorithm_version).toBeTruthy()
  })

  test('new recommendations store the new weights; earlier ones keep theirs', async ({ page, request }) => {
    const admin = await token(request, 'admin')
    const before = await apiGet(request, admin, '/admin/recommendations')
    const older = before.find((r) => r.source === 'engine')
    expect(older.weights).toEqual(DEFAULT)

    const id = await bookRequest(request, { urgency: 'high', ahead: 6 })
    const run = await request.post(`${API}/admin/scheduler/run`, { headers: auth(admin), data: {} })
    expect(run.ok()).toBeTruthy()
    const recs = (await run.json()).recommendations
    const rec = recs.find((r) => r.request_id === id)
    expect(rec, 'the new request should be placed').toBeTruthy()
    expect(rec.weights).toEqual({ urgency: 0.7, waiting: 0.2, availability: 0.1 })
    expect(rec.algorithm_version).toBe('1.0.0')
    expect(rec.reason).toContain('0.70 x urgency')
    // total = weighted sum with the stored weights
    const sum = rec.weighted.urgency + rec.weighted.waiting + rec.weighted.availability
    expect(Math.abs(sum - rec.total_score)).toBeLessThan(0.011)

    // the earlier recommendation still reports the weights that produced it
    const after = await apiGet(request, admin, '/admin/recommendations')
    expect(after.find((r) => r.id === older.id).weights).toEqual(DEFAULT)

    // and the card shows them
    await login(page, 'admin')
    await nav(page, 'Recommendations')
    await expect(page.getByText('Weights 0.70 / 0.20 / 0.10, engine version 1.0.0').first()).toBeVisible()
  })
})

test.describe('R2: capacity report', () => {
  test('groups every blocked request by specialty with its reason', async ({ request }) => {
    const admin = await token(request, 'admin')
    const report = await apiGet(request, admin, '/admin/capacity')
    const queue = await apiGet(request, admin, '/admin/queue')
    const blockedInQueue = queue.filter((q) => q.priority.blocked)

    expect(report.totals.pending).toBe(queue.length)
    expect(report.totals.blocked).toBe(blockedInQueue.length)
    expect(report.specialties.reduce((n, s) => n + s.blocked, 0)).toBe(blockedInQueue.length)
    expect(report.blocked_requests.map((b) => b.request_id).sort()).toEqual(blockedInQueue.map((q) => q.id).sort())
    for (const s of report.specialties) {
      expect(s.reasons.reduce((n, r) => n + r.count, 0)).toBe(s.blocked)
      expect(s.advice).toBeTruthy()
    }
    for (const b of report.blocked_requests) {
      expect(report.reason_labels[b.code], b.code).toBeTruthy()
      expect(b.reason).toMatch(/^No slot could be recommended/)
    }
    const doctor = await token(request, 'doctor')
    expect((await request.get(`${API}/admin/capacity`, { headers: auth(doctor) })).status()).toBe(403)
  })

  test('the capacity page shows specialties, hours and reasons', async ({ page }) => {
    await login(page, 'admin')
    await nav(page, 'Capacity')
    await expect(page.getByRole('heading', { name: 'Capacity report' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Specialties' })).toBeVisible()
    await expect(page.getByRole('row', { name: /General Medicine/ })).toContainText(/h free/)
    await expect(page.getByText('Cannot be placed').first()).toBeVisible()
  })
})
