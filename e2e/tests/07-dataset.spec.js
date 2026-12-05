// Loads the Khushi Clinic dataset (datasets/clinic) into the TEST database and checks the demo
// with realistic volume: analytics, the ranked queue, explained "could not place" cases, a full
// scheduler run, and sign-in for dataset accounts. Runs last because it rebuilds the database.
import { expect, test } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { API, apiGet, login, nav, token } from './helpers.js'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const python = path.join(root, 'backend', '.venv', 'bin', 'python')
const loader = path.join(root, 'datasets', 'tools', 'load_dataset.py')
const testDb = path.join(root, 'e2e', '.tmp', 'e2e.db')
const firstPatient = fs.readFileSync(path.join(root, 'datasets', 'clinic', 'patients.csv'), 'utf8').split('\n')[1].split(',')[1]

test.describe.configure({ mode: 'serial' })

test.describe('Khushi Clinic dataset in the demo', () => {
  test.beforeAll(() => {
    const out = execFileSync(python, [loader, '--db', testDb, '--reset', '--no-backup'], { encoding: 'utf8' })
    expect(out).toContain('patients added  : 150')
  })

  test('analytics reflects the dataset volume', async ({ page, request }) => {
    const tok = await token(request, 'admin')
    const a = await apiGet(request, tok, '/admin/analytics')
    expect(a.kpis.total_requests).toBeGreaterThan(1500)
    expect(a.kpis.upcoming_appointments).toBeGreaterThan(800)
    expect(a.kpis.avg_utilization).toBeGreaterThan(30)
    expect(a.doctor_utilization.length).toBe(16)
    expect(a.waiting_trend.filter((d) => d.avg_wait_confirmed_h !== null).length).toBeGreaterThan(7)

    await login(page, 'admin')
    await expect(page.getByRole('heading', { name: 'Analytics' })).toBeVisible()
    await expect(page.locator('.recharts-wrapper').first()).toBeVisible()
  })

  test('queue ranks ~75 requests and explains the ones it cannot place', async ({ page, request }) => {
    const tok = await token(request, 'admin')
    const q = await apiGet(request, tok, '/admin/queue')
    expect(q.length).toBeGreaterThanOrEqual(70)
    const blocked = q.filter((x) => x.priority.blocked)
    expect(blocked.length).toBeGreaterThan(0)
    for (const b of blocked) expect(b.priority.reason).toMatch(/^No slot could be recommended\./)
    // The dataset's edge cases each hit a different hard constraint
    const reasons = blocked.map((b) => b.priority.reason).join(' ')
    expect(reasons).toContain('No matching doctor is available on the preferred date')
    expect(reasons).toMatch(/not for a \d+ minute visit inside the preferred window/)

    await login(page, 'admin')
    await nav(page, 'Appointment queue')
    await expect(page.getByRole('button', { name: 'Why' })).toHaveCount(q.length)
  })

  test('scheduler run places the queue without double booking anyone', async ({ request }) => {
    const tok = await token(request, 'admin')
    const res = await request.post(`${API}/admin/scheduler/run`, { headers: { Authorization: `Bearer ${tok}` }, data: { auto_confirm: false } })
    const run = await res.json()
    expect(run.recommended).toBeGreaterThan(50)
    const recs = await apiGet(request, tok, '/admin/recommendations?status=proposed')
    const appts = (await apiGet(request, tok, '/admin/appointments?status=confirmed'))
    const byDoc = {}
    for (const x of [...recs.map((r) => [r.doctor_id, r.slot_start, r.slot_end]), ...appts.map((a) => [a.doctor_id, a.start_time, a.end_time])]) {
      (byDoc[x[0]] ||= []).push([new Date(x[1]).getTime(), new Date(x[2]).getTime()])
    }
    for (const slots of Object.values(byDoc)) {
      slots.sort((a, b) => a[0] - b[0])
      for (let i = 1; i < slots.length; i++) expect(slots[i][0]).toBeGreaterThanOrEqual(slots[i - 1][1])
    }
  })

  test('dataset doctor and patient accounts can sign in', async ({ page }) => {
    await login(page, { email: 'farah.siddiqui@khushi.health', password: 'Doctor@123', home: '/doctor' })
    await nav(page, 'Availability')
    await expect(page.getByRole('button', { name: 'Remove block' }).first()).toBeVisible()
    await page.getByRole('button', { name: 'Sign out' }).click()
    await login(page, { email: firstPatient, password: 'Patient@123', home: '/patient' })
  })
})
