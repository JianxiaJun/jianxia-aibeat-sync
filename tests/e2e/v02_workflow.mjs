/**
 * v0.2.0 workflow test: persisted history drawer, re-open archived render,
 * cancel a real running FFmpeg job from the UI, verify partial output is gone.
 * Requires the local engine on :8765 and Chrome installed.
 */
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const outDir = path.join(root, 'docs', 'screenshots')
const chromeExe = process.env.JX_CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe'
const appUrl = process.env.JX_APP_URL || 'http://127.0.0.1:8765/'
const port = 9342
const profile = path.join(os.tmpdir(), `jx-v02-e2e-${Date.now()}`)
const chrome = spawn(chromeExe, ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--autoplay-policy=no-user-gesture-required', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--window-size=1600,1000', 'about:blank'], { stdio: 'ignore' })
const sleep = ms => new Promise(r => setTimeout(r, ms))
async function findTarget() {
  for (let i = 0; i < 80; i++) {
    try { const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page'); if (page) return page } catch { /* boot */ }
    await sleep(150)
  }
  throw new Error('No Chrome target')
}
const target = await findTarget()
const ws = new WebSocket(target.webSocketDebuggerUrl)
await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject })
let nextId = 1
const pending = new Map()
const exceptions = []
ws.onmessage = ev => {
  const msg = JSON.parse(ev.data)
  if (msg.id && pending.has(msg.id)) { const { resolve, reject } = pending.get(msg.id); pending.delete(msg.id); msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result) }
  else if (msg.method === 'Runtime.exceptionThrown') exceptions.push(msg.params.exceptionDetails.exception?.description || msg.params.exceptionDetails.text)
}
const send = (method, params = {}) => new Promise((resolve, reject) => { const id = nextId++; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })) })
async function evaluate(expression) {
  const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text)
  return r.result.value
}
async function waitFor(expression, timeoutMs, label) {
  const started = Date.now()
  while (Date.now() - started < timeoutMs) { if (await evaluate(expression)) return true; await sleep(140) }
  throw new Error(`Timeout: ${label || expression}`)
}
async function shot(name) { const r = await send('Page.captureScreenshot', { format: 'png', fromSurface: true }); fs.writeFileSync(path.join(outDir, name), Buffer.from(r.data, 'base64')); console.log('SHOT', name) }
const report = { exceptions }
const ready = `!!document.querySelector('#jxGenerateBtn') && !document.querySelector('#jxGenerateBtn').disabled && document.querySelector('.jx-audio-card .jx-analyzed')?.textContent?.includes('已分析')`
const listOutputs = async () => (await (await fetch('http://127.0.0.1:8765/api/v1/jobs?limit=1')).json()).items[0]

try {
  await send('Runtime.enable'); await send('Page.enable'); await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false })
  await send('Page.navigate', { url: appUrl })
  await waitFor(`document.querySelector('.jx-brand-title') && ${ready}`, 30000, 'app ready')
  await sleep(450)
  report.version = await evaluate(`({version:document.querySelector('.jx-version').textContent,title:document.title,historyButton:!!document.querySelector('#jxHistoryBtn'),badge:document.querySelector('.jx-history-count')?.textContent||'0'})`)

  // 1. Open persisted history drawer.
  await evaluate(`[...document.querySelectorAll('.jx-nav-item')].find(b=>b.getAttribute('aria-label')==='历史记录').click()`)
  await waitFor(`!!document.querySelector('.jx-history-panel') && !document.querySelector('.jx-history-empty')`, 8000, 'history panel')
  await sleep(420)
  report.history = await evaluate(`({items:document.querySelectorAll('.jx-history-card').length,succeeded:document.querySelectorAll('.jx-history-card.is-succeeded').length,cancelled:document.querySelectorAll('.jx-history-card.is-cancelled').length,first:document.querySelector('.jx-history-card')?.innerText.replace(/\\s+/g,' ').trim().slice(0,150),panelWidth:Math.round(document.querySelector('.jx-history-panel').getBoundingClientRect().width)})`)
  await shot('09-v02-history-drawer.png')

  // 2. Re-open the newest archived successful render in the stage.
  await evaluate(`document.querySelector('.jx-history-card.is-clickable').click()`)
  await waitFor(`!!document.querySelector('.jx-result-video') && !document.querySelector('.jx-history-panel')`, 12000, 'history result restored')
  await sleep(900)
  report.restored = await evaluate(`(() => { const v=document.querySelector('.jx-result-video'); return {status:document.querySelector('.jx-status-pill').textContent.trim(),src:v.getAttribute('src'),duration:v.duration,videoWidth:v.videoWidth,videoHeight:v.videoHeight,playing:!v.paused,aspect:document.querySelector('#jxPoster').dataset.aspect,toast:document.querySelector('#jxToast').textContent.trim()} })()`)
  await shot('10-v02-history-preview.png')

  // 3. Fresh page → start a real render → cancel cooperatively via API through UI.
  await send('Page.navigate', { url: appUrl })
  await waitFor(`document.querySelector('.jx-brand-title') && ${ready}`, 30000, 'reload ready')
  await evaluate(`document.querySelector('#jxGenerateBtn').click()`)
  await waitFor(`(() => { const o=document.querySelector('.jx-render-overlay'); return o && parseInt(o.querySelector('.jx-render-ring span')?.textContent||'0',10) >= 15; })()`, 20000, 'render reaches 15%')
  await evaluate(`document.querySelector('.jx-cancel-btn').click()`)
  await sleep(90)
  report.cancelling = await evaluate(`({button:document.querySelector('.jx-cancel-btn')?.textContent.trim(),disabled:document.querySelector('.jx-cancel-btn')?.disabled,pill:document.querySelector('.jx-status-pill').textContent.trim(),sub:document.querySelector('.jx-render-sub')?.textContent})`)
  await shot('11-v02-cancelling.png')
  await waitFor(`!document.querySelector('.jx-render-overlay') && !document.querySelector('.jx-result-video')`, 15000, 'render cancelled and overlay closed')
  await sleep(450)
  report.cancelled = await evaluate(`({toast:document.querySelector('#jxToast').textContent.trim(),hasVideo:!!document.querySelector('.jx-result-video'),button:document.querySelector('#jxGenerateBtn').textContent.replace(/\\s+/g,' ').trim(),status:document.querySelector('.jx-status-pill').textContent.trim(),badge:document.querySelector('.jx-history-count')?.textContent})`)
  const latest = await listOutputs()
  report.cancelledJob = { status: latest.status, result: latest.result, message: latest.message }
  await shot('12-v02-cancelled.png')

  // 4. History drawer now shows the fresh cancelled job above previous successful renders.
  await evaluate(`[...document.querySelectorAll('.jx-nav-item')].find(b=>b.getAttribute('aria-label')==='历史记录').click()`)
  await waitFor(`document.querySelectorAll('.jx-history-card').length > 0`, 8000, 'history after cancel')
  await sleep(450)
  report.historyAfterCancel = await evaluate(`({topClass:document.querySelector('.jx-history-card').className,topText:document.querySelector('.jx-history-card').innerText.replace(/\\s+/g,' ').trim().slice(0,160),items:document.querySelectorAll('.jx-history-card').length})`)
  await shot('13-v02-history-after-cancel.png')
} catch (error) {
  report.failure = String(error?.stack || error)
  try { await shot('99-v02-failure.png') } catch { /* noop */ }
} finally {
  console.log('REPORT ' + JSON.stringify(report, null, 2) + '\nEND_REPORT')
  try { await send('Browser.close') } catch { /* noop */ }
  await sleep(450); try { chrome.kill() } catch { /* noop */ }
  try { fs.rmSync(profile, { recursive: true, force: true, maxRetries: 4, retryDelay: 200 }) } catch { /* temp */ }
  ws.close(); process.exit(report.failure ? 1 : 0)
}
