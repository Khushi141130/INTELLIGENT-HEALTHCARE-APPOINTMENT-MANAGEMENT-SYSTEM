// Render each <section class="diagram"> of docs/diagrams/diagrams.html to a PNG.
//   node tools/render_diagrams.mjs
import { chromium } from '@playwright/test'
import path from 'node:path'
import url from 'node:url'

const here = path.dirname(url.fileURLToPath(import.meta.url))
const src = path.resolve(here, '../../docs/diagrams/diagrams.html')
const out = path.resolve(here, '../../docs/diagrams')
const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1700, height: 1200 }, deviceScaleFactor: 2 })
await page.goto(url.pathToFileURL(src).href)
for (const el of await page.locator('section.diagram').all()) {
  const id = await el.getAttribute('id')
  await el.screenshot({ path: path.join(out, `${id}.png`) })
  console.log('rendered', id)
}
await browser.close()
