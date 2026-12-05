// The core story of the product, end to end across all three roles:
// patient requests -> admin runs the engine -> doctor/admin decide -> patient sees the result.
import { expect, test } from '@playwright/test'
import { apiGet, login, logout, nav, nextWeekday, token } from './helpers.js'

test.describe.configure({ mode: 'serial' })

test.describe('Scheduling workflow across roles', () => {
  test('patient submits a critical cardiology request', async ({ page }) => {
    await login(page, 'patient')
    await nav(page, 'Book appointment')
    await page.getByLabel('Specialty').selectOption({ label: 'Cardiology' })
    await page.getByLabel('Appointment length').selectOption('30')
    await page.getByLabel('Preferred date').fill(nextWeekday(1))
    await page.getByLabel('Earliest start').fill('09:00')
    await page.getByLabel('Latest finish').fill('17:00')
    await page.getByRole('radio', { name: /Critical/ }).check()
    await page.getByLabel('Reason for visit').fill('E2E workflow: chest pain on exertion')
    await page.getByRole('button', { name: 'Submit request' }).click()
    await expect(page.getByRole('heading', { name: 'Request received' })).toBeVisible()
  })

  test('admin runs the scheduler and recommendations are created', async ({ page }) => {
    await login(page, 'admin')
    await nav(page, 'Appointment queue')
    await expect(page.getByRole('button', { name: 'Why' }).first()).toBeVisible()
    await page.getByRole('button', { name: 'Run scheduler' }).click()
    await expect(page.getByText(/recommendations created/).first()).toBeVisible()

    await nav(page, 'Recommendations')
    await expect(page.getByRole('heading', { name: 'Recommendations' })).toBeVisible()
    await expect(page.getByText('How the priority score was built').first()).toBeVisible()
    await expect(page.getByRole('button', { name: 'Confirm' }).first()).toBeVisible()
  })

  test('engine output is explainable and respects the weights', async ({ request }) => {
    const tok = await token(request, 'admin')
    const recs = await apiGet(request, tok, '/admin/recommendations?status=proposed')
    expect(recs.length).toBeGreaterThan(0)
    for (const r of recs) {
      const expected = 0.5 * r.urgency_score + 0.3 * r.waiting_score + 0.2 * r.availability_score
      expect(Math.abs(expected - r.total_score)).toBeLessThan(0.05)
      expect(r.reason).toMatch(/Hard constraints passed/)
      expect(new Date(r.slot_start).getTime()).toBeGreaterThan(Date.now())
    }
    // No doctor is double booked across proposals
    const byDoc = {}
    for (const r of recs) (byDoc[r.doctor_id] ||= []).push([new Date(r.slot_start), new Date(r.slot_end)])
    for (const slots of Object.values(byDoc)) {
      slots.sort((a, b) => a[0] - b[0])
      for (let i = 1; i < slots.length; i++) expect(slots[i][0] >= slots[i - 1][1]).toBeTruthy()
    }
  })

  test('patient sees the proposed slot with the reasoning', async ({ page }) => {
    await login(page, 'patient')
    await nav(page, 'My appointments')
    await expect(page.getByText(/^Proposed: /).first()).toBeVisible()
    await nav(page, 'Recommendations')
    await expect(page.getByText('How the priority score was built').first()).toBeVisible()
  })

  test('doctor accepts one recommendation and rejects another', async ({ page }) => {
    await login(page, 'doctor')
    await nav(page, 'Recommendations')
    const accept = page.getByRole('button', { name: 'Accept' })
    await expect(accept.first()).toBeVisible()
    const n = await accept.count()
    await accept.first().click()
    await expect(page.getByText('Appointment confirmed').first()).toBeVisible()
    await expect(accept).toHaveCount(n - 1)

    test.skip(n < 2, 'only one recommendation for this doctor')
    await page.getByRole('button', { name: 'Reject' }).first().click()
    const dialog = page.getByRole('dialog')
    await dialog.getByLabel('Note for the scheduler').fill('E2E: in surgery at that time')
    await dialog.getByRole('button', { name: 'Reject' }).click()
    await expect(page.getByText('back in the queue').first()).toBeVisible()
  })

  test('admin confirms the remaining recommendations', async ({ page }) => {
    await login(page, 'admin')
    await nav(page, 'Recommendations')
    // The run produced proposals for several specialties, so some remain for other doctors
    const confirm = page.getByRole('button', { name: 'Confirm' })
    await expect(confirm.first()).toBeVisible()
    const n = await confirm.count()
    await confirm.first().click()
    await expect(page.getByText('Appointment confirmed').first()).toBeVisible()
    await expect(confirm).toHaveCount(n - 1)
  })

  test('re-running the scheduler never re-offers a rejected slot', async ({ request }) => {
    const tok = await token(request, 'admin')
    const h = { Authorization: `Bearer ${tok}` }
    const all = await apiGet(request, tok, '/admin/recommendations')
    const rejected = all.filter((r) => r.status === 'rejected')
    await request.post('http://127.0.0.1:8100/api/admin/scheduler/run', { headers: h, data: { auto_confirm: false } })
    const fresh = await apiGet(request, tok, '/admin/recommendations?status=proposed')
    for (const rj of rejected) {
      expect(fresh.find((f) => f.request_id === rj.request_id && f.doctor_id === rj.doctor_id && f.slot_start === rj.slot_start)).toBeUndefined()
    }
  })

  test('patient sees a confirmed appointment', async ({ page }) => {
    await login(page, 'patient')
    await nav(page, 'My appointments')
    await page.getByRole('tab', { name: 'All history' }).click()
    await expect(page.getByText('Confirmed').first()).toBeVisible()
    await logout(page)
  })
})
