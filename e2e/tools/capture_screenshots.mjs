// Capture screenshots of the running app for the paper (Appendix C).
//
//   BASE=http://localhost:5190 OUT=../docs/screenshots node tools/capture_screenshots.mjs
//
// Point BASE at a stack that has the Khushi Clinic dataset loaded into a throwaway database:
// this script RUNS THE SCHEDULER and accepts a recommendation, so it changes data.
import { chromium } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'

const BASE = process.env.BASE || 'http://localhost:5190'
const OUT = path.resolve(process.env.OUT || '../docs/screenshots')
fs.mkdirSync(OUT, { recursive: true })

const ACC = {
  admin: ['admin@khushi.health', 'Admin@123', '/admin'],
  doctor: ['aarav.mehta@khushi.health', 'Doctor@123', '/doctor'],
  derm: ['rohan.iyer@khushi.health', 'Doctor@123', '/doctor'],
  naveen: ['naveen.das6@example.com', 'Patient@123', '/patient'],
  lakshmi: ['lakshmi.pandey135@example.com', 'Patient@123', '/patient'],
}

const browser = await chromium.launch()
const shots = []

async function session(who, viewport = { width: 1440, height: 900 }) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: 2, colorScheme: 'light' })
  const page = await ctx.newPage()
  const [email, pw, home] = ACC[who]
  await page.goto(BASE + '/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(pw)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.waitForURL(new RegExp(home + '$'))
  await page.waitForLoadState('networkidle')
  return { ctx, page }
}

async function shot(page, name, opts = {}) {
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(600) // let charts and transitions settle
  const file = path.join(OUT, name + '.png')
  await page.screenshot({ path: file, fullPage: !!opts.full, ...(opts.clip ? { clip: opts.clip } : {}) })
  shots.push(name)
  console.log('saved', name)
}

async function go(page, url) {
  await page.goto(BASE + url)
  await page.waitForLoadState('networkidle')
}

// 1. Login page
{
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
  const page = await ctx.newPage()
  await page.goto(BASE + '/login')
  await shot(page, 'c01_login')
  await ctx.close()
}

// 2-4. Administrator before the scheduler runs
{
  const { ctx, page } = await session('admin')
  await shot(page, 'c02_admin_analytics', { full: true })
  await go(page, '/admin/queue')
  await shot(page, 'c03_admin_queue')
  await page.getByRole('button', { name: 'Why' }).first().click()
  await page.getByRole('dialog').waitFor()
  await shot(page, 'c04_queue_why_dialog')
  await page.getByRole('dialog').getByRole('button', { name: 'Close' }).click()
  // override dialog for the first request in the queue
  await page.getByRole('button', { name: 'Override' }).first().click()
  await page.getByRole('dialog').waitFor()
  await page.getByRole('dialog').getByLabel('Reason for override').fill('Patient can only attend this slot (demo)')
  await shot(page, 'c05_override_dialog')
  await page.keyboard.press('Escape')
  await page.waitForTimeout(300)
  // run the scheduler and show the result
  await go(page, '/admin/queue')
  await page.getByRole('button', { name: 'Run scheduler' }).click()
  await page.getByText(/recommendations created/).first().waitFor()
  await page.waitForTimeout(500)
  await shot(page, 'c06_scheduler_run')
  await go(page, '/admin/recommendations')
  await shot(page, 'c07_admin_recommendations')
  await go(page, '/admin/audit')
  await shot(page, 'c08_audit_logs')
  await go(page, '/admin/users')
  await shot(page, 'c09_users')
  await ctx.close()
}

// 5. Doctor: recommendations, accept one, schedule, availability
{
  const { ctx, page } = await session('doctor')
  await shot(page, 'c10_doctor_dashboard')
  await go(page, '/doctor/recommendations')
  await shot(page, 'c11_doctor_recommendations')
  const accept = page.getByRole('button', { name: 'Accept' }).first()
  if (await accept.count()) {
    await accept.click()
    await page.getByText('Appointment confirmed').first().waitFor().catch(() => {})
  }
  await go(page, '/doctor/schedule')
  await shot(page, 'c12_doctor_schedule')
  await go(page, '/doctor/availability')
  await shot(page, 'c13_doctor_availability')
  await ctx.close()
}

// 6. Patient views
{
  const { ctx, page } = await session('naveen')
  await shot(page, 'c14_patient_dashboard')
  await go(page, '/patient/book')
  await page.getByLabel('Specialty').selectOption({ label: 'Cardiology' })
  await page.getByLabel('Appointment length').selectOption('30')
  await page.getByLabel('Earliest start').fill('09:00')
  await page.getByLabel('Latest finish').fill('13:00')
  await page.getByRole('radio', { name: /Urgent/ }).check()
  await page.getByLabel('Reason for visit').fill('Palpitations at night')
  await shot(page, 'c15_patient_booking_form', { full: true })
  await go(page, '/patient/appointments')
  await shot(page, 'c16_patient_requests')
  await go(page, '/patient/recommendations')
  await shot(page, 'c17_patient_recommendations')
  await ctx.close()
}

// 7. Responsive (phone) view
{
  const { ctx, page } = await session('lakshmi', { width: 390, height: 844 })
  await shot(page, 'c18_mobile_patient')
  await ctx.close()
}

await browser.close()
fs.writeFileSync(path.join(OUT, 'index.json'), JSON.stringify({ base: BASE, captured: new Date().toISOString(), shots }, null, 2))
