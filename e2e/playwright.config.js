// End-to-end tests for Jeevan HealthCare.
//
// The suite starts its OWN copy of the stack so it never touches the demo database:
//   API  -> http://127.0.0.1:8100  (fresh SQLite file in e2e/.tmp, seeded on start)
//   Web  -> http://localhost:5180   (Vite dev server pointed at the test API)
// Tests share one database and run in file order (01, 02, ...), one worker.
import { defineConfig, devices } from '@playwright/test'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const root = path.resolve(here, '..')
const backend = path.join(root, 'backend')
const frontend = path.join(root, 'frontend')
const tmp = path.join(here, '.tmp')
const dbFile = path.join(tmp, 'e2e.db')

export const API_PORT = 8100
export const WEB_PORT = 5180

export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  timeout: 45_000,
  expect: { timeout: 10_000 },
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'playwright-report' }]],
  outputDir: 'test-results',
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
    viewport: { width: 1440, height: 900 },
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } } }],
  webServer: [
    {
      // Wipe the test DB, then start the API. The app creates tables and seeds demo data on startup.
      command: `mkdir -p "${tmp}" && rm -f "${dbFile}" && "${backend}/.venv/bin/python" -m uvicorn app.main:app --app-dir "${backend}" --host 127.0.0.1 --port ${API_PORT}`,
      cwd: backend,
      url: `http://127.0.0.1:${API_PORT}/api/health`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        DATABASE_URL: `sqlite:///${dbFile}`,
        CORS_ORIGINS: `http://localhost:${WEB_PORT},http://127.0.0.1:${WEB_PORT}`,
        SECRET_KEY: 'e2e-only-secret',
      },
    },
    {
      command: `npm run dev -- --port ${WEB_PORT} --strictPort`,
      cwd: frontend,
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: { VITE_API_URL: `http://127.0.0.1:${API_PORT}/api` },
    },
  ],
})
