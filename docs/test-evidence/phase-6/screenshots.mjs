// Phase 6 screenshots with headless Google Chrome, driven over the DevTools protocol
// (Node's built-in WebSocket; no Playwright on the Mac).
// The project list is newest first, and the re-imported export (project 2) is now the
// newest, so the script picks project 1 in the project picker before each capture.
//
// Usage (backend on :8000 and frontend on :5173 running):
//   node docs/test-evidence/phase-6/screenshots.mjs docs/test-evidence/phase-6
import { spawn } from 'node:child_process'
import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'

const outDir = resolve(process.argv[2] ?? '.')
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
const PORT = 9333
const profile = mkdtempSync(join(tmpdir(), 'sitesync-shot-'))
const chrome = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', `--remote-debugging-port=${PORT}`,
  `--user-data-dir=${profile}`, '--window-size=1280,2600', 'about:blank',
], { stdio: 'ignore' })

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

async function target() {
  for (let i = 0; i < 50; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json()
      const page = list.find((t) => t.type === 'page')
      if (page) return page.webSocketDebuggerUrl
    } catch {}
    await sleep(200)
  }
  throw new Error('Chrome did not start')
}

const ws = new WebSocket(await target())
await new Promise((r) => ws.addEventListener('open', r, { once: true }))
let nextId = 1
const pending = new Map()
ws.addEventListener('message', (e) => {
  const msg = JSON.parse(e.data)
  if (msg.id && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id)
    pending.delete(msg.id)
    msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result)
  }
})
const send = (method, params = {}) =>
  new Promise((resolve, reject) => {
    const id = nextId++
    pending.set(id, { resolve, reject })
    ws.send(JSON.stringify({ id, method, params }))
  })
const evaluate = async (expression) =>
  (await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })).result.value

async function waitFor(expression, what, ms = 15000) {
  for (let t = 0; t < ms; t += 250) {
    if (await evaluate(expression)) return
    await sleep(250)
  }
  throw new Error(`Timed out waiting for ${what}`)
}

// Set a React-controlled <select> and fire the change event React listens for.
const pick = (selector, value) => evaluate(`(() => {
  const el = document.querySelector(${JSON.stringify(selector)})
  if (!el) return false
  Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set.call(el, ${JSON.stringify(value)})
  el.dispatchEvent(new Event('change', { bubbles: true }))
  return true
})()`)

async function shot(file, height) {
  await send('Emulation.setDeviceMetricsOverride', { width: 1280, height, deviceScaleFactor: 1, mobile: false })
  await sleep(500)
  const { data } = await send('Page.captureScreenshot', { format: 'png' })
  writeFileSync(join(outDir, file), Buffer.from(data, 'base64'))
  console.log('saved', file)
}

try {
  await send('Page.enable')
  await send('Runtime.enable')
  await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 2600, deviceScaleFactor: 1, mobile: false })
  await send('Page.navigate', { url: 'http://localhost:5173/?as=planner' })
  await waitFor(`!!document.querySelector('#project-picker')`, 'project picker')
  await pick('#project-picker', '1')
  await waitFor(`!!document.querySelector('[data-testid=applied] tbody tr')`, 'schedule updates table')
  await waitFor(`!!document.querySelector('[data-testid=audit] tbody tr')`, 'audit table')
  await sleep(1500)
  console.log('applied rows:', await evaluate(`document.querySelectorAll('[data-testid=applied] tbody tr').length`))
  console.log('audit rows:', await evaluate(`document.querySelectorAll('[data-testid=audit] tbody tr').length`))
  const pageHeight = await evaluate(`document.documentElement.scrollHeight`)
  await shot('phase6-planner.png', Math.min(Math.max(pageHeight, 2600), 6000))

  // Schedule viewer: only started work (in progress, then completed), project 1.
  // Clip to the viewer: from the search row down to the end of the activity table.
  for (const [status, file] of [['IN_PROGRESS', 'phase6-schedule-in-progress.png'], ['COMPLETED', 'phase6-schedule-completed.png']]) {
    await pick('#status-filter', status)
    await sleep(1500)
    const box = await evaluate(`(() => {
      const top = document.querySelector('#status-filter').getBoundingClientRect().top + window.scrollY - 60
      const tables = [...document.querySelectorAll('table')]
      const last = tables[tables.length - 1].getBoundingClientRect()
      return { top, bottom: last.bottom + window.scrollY + 20 }
    })()`)
    const { data } = await send('Page.captureScreenshot', {
      format: 'png', captureBeyondViewport: true,
      clip: { x: 0, y: box.top, width: 1280, height: box.bottom - box.top, scale: 1 },
    })
    writeFileSync(join(outDir, file), Buffer.from(data, 'base64'))
    console.log('saved', file)
  }
} finally {
  ws.close()
  chrome.kill()
}
