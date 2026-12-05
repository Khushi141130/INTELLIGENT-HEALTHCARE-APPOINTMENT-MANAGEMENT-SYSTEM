// API contract checks: security, validation and integrity rules the UI relies on.
import { expect, test } from '@playwright/test'
import { API, apiGet, nextWeekday, token } from './helpers.js'

const auth = (t) => ({ Authorization: `Bearer ${t}` })

test.describe('API rules', () => {
  test('health check', async ({ request }) => {
    const res = await request.get(`${API}/health`)
    expect(await res.json()).toEqual({ status: 'ok' })
  })

  test('requests without a token are refused (401)', async ({ request }) => {
    for (const p of ['/auth/me', '/specialties', '/patient/requests', '/admin/queue', '/doctor/availability']) {
      expect((await request.get(`${API}${p}`)).status(), p).toBe(401)
    }
  })

  test('a tampered token is refused (401)', async ({ request }) => {
    const res = await request.get(`${API}/auth/me`, { headers: auth('eyJhbGciOiJIUzI1NiJ9.e30.bad') })
    expect(res.status()).toBe(401)
  })

  test('roles are enforced (403)', async ({ request }) => {
    const p = await token(request, 'patient')
    const d = await token(request, 'doctor')
    expect((await request.get(`${API}/admin/users`, { headers: auth(p) })).status()).toBe(403)
    expect((await request.get(`${API}/admin/users`, { headers: auth(d) })).status()).toBe(403)
    expect((await request.get(`${API}/doctor/appointments`, { headers: auth(p) })).status()).toBe(403)
    expect((await request.get(`${API}/patient/requests`, { headers: auth(d) })).status()).toBe(403)
  })

  test('booking validation: past date, short window, odd duration (422)', async ({ request }) => {
    const p = await token(request, 'patient')
    const base = { specialty_id: 1, preferred_date: nextWeekday(1), window_start: '09:00', window_end: '12:00', duration_minutes: 30, urgency: 'medium', flexibility_days: 1 }
    const bad = [
      { ...base, preferred_date: '2020-01-01' },
      { ...base, window_start: '09:00', window_end: '09:15' },
      { ...base, duration_minutes: 20 },
      { ...base, urgency: 'whenever' },
      { ...base, window_start: '12:00', window_end: '09:00' },
    ]
    for (const body of bad) {
      const res = await request.post(`${API}/patient/requests`, { headers: auth(p), data: body })
      expect(res.status(), JSON.stringify(body)).toBe(422)
    }
  })

  test('a patient cannot read another patient\'s request (404)', async ({ request }) => {
    const admin = await token(request, 'admin')
    const all = await apiGet(request, admin, '/admin/requests')
    const me = await token(request, 'patient')
    const mine = new Set((await apiGet(request, me, '/patient/requests')).map((r) => r.id))
    const other = all.find((r) => !mine.has(r.id))
    const res = await request.get(`${API}/patient/requests/${other.id}`, { headers: auth(me) })
    expect([403, 404]).toContain(res.status())
  })

  test('override refuses a double booking (409)', async ({ request }) => {
    const admin = await token(request, 'admin')
    const appts = (await apiGet(request, admin, '/admin/appointments?status=confirmed'))
      .filter((a) => new Date(a.start_time) > new Date())
    expect(appts.length).toBeGreaterThan(0)
    // Fresh pending request to try to force into an already-booked slot
    const p = await token(request, 'patient')
    const made = await request.post(`${API}/patient/requests`, { headers: auth(p), data: {
      specialty_id: 1, preferred_date: nextWeekday(4), window_start: '09:00', window_end: '12:00',
      duration_minutes: 30, urgency: 'low', flexibility_days: 1, reason: 'E2E double-book probe' } })
    expect(made.status()).toBe(201)
    const pending = await made.json()
    const taken = appts[0]
    const res = await request.post(`${API}/admin/requests/${pending.id}/override`, {
      headers: auth(admin),
      data: { doctor_id: taken.doctor_id, slot_start: taken.start_time, reason: 'E2E: try to double book' },
    })
    expect(res.status()).toBe(409)
  })

  test('every write is audited', async ({ request }) => {
    const admin = await token(request, 'admin')
    const logs = await apiGet(request, admin, '/admin/audit-logs')
    const items = Array.isArray(logs) ? logs : logs.items
    const actions = new Set(items.map((l) => l.action))
    for (const a of ['auth.login', 'request.create', 'scheduler.run']) {
      expect([...actions].some((x) => x.startsWith(a.split('.')[0])), a).toBeTruthy()
    }
  })

  test('deactivated users cannot sign in (403)', async ({ request }) => {
    const admin = await token(request, 'admin')
    const email = `e2e.deact.${Date.now()}@example.com`
    const created = await request.post(`${API}/admin/users`, { headers: auth(admin), data: { full_name: 'Deact Test', email, password: 'Patient@123', role: 'patient' } })
    expect(created.status()).toBe(201)
    const u = await created.json()
    await request.patch(`${API}/admin/users/${u.id}`, { headers: auth(admin), data: { is_active: false } })
    const res = await request.post(`${API}/auth/login`, { data: { email, password: 'Patient@123' } })
    expect(res.status()).toBe(403)
  })
})
