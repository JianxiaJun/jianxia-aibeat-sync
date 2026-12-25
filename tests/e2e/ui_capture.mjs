/**
 * Real-browser smoke test + screenshot capture for the running JIANXIA app.
 * Usage: start run.ps1 (or engine on :8765), then `node tests/e2e/ui_capture.mjs`.
 * Uses only Node 22+ built-ins and the locally installed Chrome.
 */
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const root = path.resolve(here, '..', '..')
const outDir = path.join(root, 'docs', 'screenshots')
fs.mkdirSync(outDir, { recursive: true })
const chromeExe = process.env.JX_CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe'
const appUrl = process.env.JX_APP_URL || 'http://127.0.0.1:8765/'
const port = 9341
const profile = path.join(os.tmpdir(), `jx-ui-e2e-${Date.now()}`)
const chrome = spawn(chromeExe, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run', '--no-default-browser-check',
  '--autoplay-policy=no-user-gesture-required', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
  '--window-size=1600,1000', 'about:blank',
], { stdio: 'ignore' })

const sleep = ms => new Promise(r => setTimeout(r, ms))
async function target() {
  for (let i = 0; i < 80; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()
      const page = list.find(t => t.type === 'page')
      if (page) return page
    } catch { /* still booting */ }
    await sleep(150)
  }
  throw new Error('Chrome DevTools endpoint did not become ready')
}
const page = await target()
const ws = new WebSocket(page.webSocketDebuggerUrl)
await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject })
let nextId = 1
const pending = new Map()
const exceptions = []
ws.onmessage = ev => {
  const msg = JSON.parse(ev.data)
  if (msg.id && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id)
    pending.delete(msg.id)
    if (msg.error) reject(new Error(msg.error.message)); else resolve(msg.result)
  } else if (msg.method === 'Runtime.exceptionThrown') {
    exceptions.push(msg.params.exceptionDetails.exception?.description || msg.params.exceptionDetails.text)
  }
}
function send(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = nextId++
    pending.set(id, { resolve, reject })
    ws.send(JSON.stringify({ id, method, params }))
  })
}
async function evaluate(expression) {
  const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text)
  return r.result.value
}
async function waitFor(expression, timeoutMs, label) {
  const start = Date.now()
  while (Date.now() - start < timeoutMs) {
    if (await evaluate(expression)) return true
    await sleep(180)
  }
  throw new Error(`Timed out waiting for ${label || expression}`)
}
async function shot(name) {
  const r = await send('Page.captureScreenshot', { format: 'png', fromSurface: true })
  fs.writeFileSync(path.join(outDir, name), Buffer.from(r.data, 'base64'))
  console.log('SHOT', name)
}
async function mouse(type, x, y, extra = {}) {
  await send('Input.dispatchMouseEvent', { type, x, y, ...extra })
}

const report = { exceptions }
const ready = `!!document.querySelector('#jxGenerateBtn') && !document.querySelector('#jxGenerateBtn').disabled && document.querySelector('.jx-audio-card .jx-analyzed')?.textContent?.includes('已分析')`
try {
  await send('Runtime.enable')
  await send('Page.enable')
  await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false })
  await send('Page.navigate', { url: appUrl })
  await waitFor(`document.querySelector('.jx-brand-title')?.textContent === '剑侠AI卡点工具' && ${ready}`, 45000, 'real Beat This analysis')
  await sleep(500)

  report.initial = await evaluate(`(() => {
    const txt = s => document.querySelector(s)?.textContent?.replace(/\\s+/g,' ').trim()
    return {
      title: document.title, brand: txt('.jx-brand-title'), version: txt('.jx-version'),
      status: txt('.jx-status-pill'), audio: txt('.jx-track-title'), meta: txt('.jx-track-meta'),
      threshold: txt('.jx-info-pill.is-threshold b'), cuts: txt('.jx-info-pill.is-cuts b'),
      bpm: txt('.jx-float-tempo b'), tempoEngine: txt('.jx-float-tempo .jx-float-label'),
      generate: txt('#jxGenerateBtn'), enginePill: txt('.jx-engine-pill'), engineTitle: document.querySelector('.jx-engine-pill')?.title,
      chart: (()=>{const c=document.querySelector('#jxChart');return [c.width,c.height]})(),
      railScroll: (()=>{const r=document.querySelector('.jx-rail-scroll');return [r.scrollHeight,r.clientHeight]})(),
      overflowX: document.documentElement.scrollWidth - innerWidth
    }
  })()`)
  await shot('01-live-dark.png')

  // Light theme on the real data.
  await evaluate(`document.querySelector('#jxThemeToggle').click()`)
  await sleep(700)
  report.light = await evaluate(`({theme:document.documentElement.dataset.theme,bg:getComputedStyle(document.body).backgroundColor})`)
  await shot('04-live-light.png')
  await evaluate(`document.querySelector('#jxThemeToggle').click()`)
  await sleep(450)

  // Landscape layout of the real UI (no re-render yet).
  await evaluate(`document.querySelector('[data-aspect="landscape"]').click()`)
  await sleep(450)
  report.landscape = await evaluate(`(() => { const p=document.querySelector('#jxPoster').getBoundingClientRect(), s=document.querySelector('.jx-stage-view').getBoundingClientRect(); return {aspect:document.querySelector('#jxPoster').dataset.aspect,ratio:document.querySelector('.jx-spec-chip.is-accent').textContent,res:document.querySelector('.jx-spec-chip:nth-child(2)').textContent,poster:[p.width,p.height],stage:[s.width,s.height]} })()`)
  await shot('02-live-landscape.png')
  await evaluate(`document.querySelector('[data-aspect="portrait"]').click()`)
  await sleep(350)

  // Drag the real analysis threshold on the canvas.
  const canvasRect = await evaluate(`document.querySelector('#jxChart').getBoundingClientRect().toJSON()`)
  const threshold0 = Number(await evaluate(`document.querySelector('.jx-info-pill.is-threshold b').textContent`))
  const x = canvasRect.x + canvasRect.width * 0.51
  const y0 = canvasRect.y + 11 + (1 - threshold0) * (canvasRect.height - 21)
  const y1 = canvasRect.y + 11 + (1 - 0.36) * (canvasRect.height - 21)
  await mouse('mouseMoved', x, y0, { button: 'none' })
  await mouse('mousePressed', x, y0, { button: 'left', buttons: 1, clickCount: 1 })
  await mouse('mouseMoved', x, (y0 + y1) / 2, { button: 'left', buttons: 1 })
  await mouse('mouseMoved', x, y1, { button: 'left', buttons: 1 })
  await mouse('mouseReleased', x, y1, { button: 'left', buttons: 0, clickCount: 1 })
  await sleep(250)
  report.thresholdDrag = await evaluate(`({threshold:document.querySelector('.jx-info-pill.is-threshold b').textContent,cuts:document.querySelector('.jx-info-pill.is-cuts b').textContent,floatCuts:document.querySelector('.jx-float-cuts b').textContent})`)

  // Reload so the real render uses the model's suggested threshold again.
  await send('Page.navigate', { url: appUrl })
  await waitFor(`document.querySelector('.jx-brand-title') && ${ready}`, 30000, 'reload')
  await sleep(350)
  await evaluate(`document.querySelector('#jxGenerateBtn').click()`)
  await waitFor(`(() => { const o=document.querySelector('.jx-render-overlay'); if(!o) return false; return parseInt(o.querySelector('.jx-render-ring span')?.textContent||'0',10) >= 28; })()`, 20000, 'real render progress')
  report.duringRender = await evaluate(`(() => { const o=document.querySelector('.jx-render-overlay'); return {pct:o.querySelector('.jx-render-ring span').textContent,title:o.querySelector('.jx-render-title').textContent,sub:o.querySelector('.jx-render-sub').textContent,button:document.querySelector('#jxGenerateBtn').textContent.replace(/\\s+/g,' ').trim(),status:document.querySelector('.jx-status-pill').textContent.trim()} })()`)
  await shot('05-live-rendering.png')

  await waitFor(`document.querySelector('.jx-poster.has-result video') && document.querySelector('.jx-status-pill')?.textContent.includes('成片已生成')`, 120000, 'real FFmpeg render result')
  report.rendered = await evaluate(`(() => { const v=document.querySelector('.jx-result-video'); return {status:document.querySelector('.jx-status-pill').textContent.trim(),statusClass:document.querySelector('.jx-status-pill').className,videoUrl:v.getAttribute('src'),duration:v.duration,videoWidth:v.videoWidth,videoHeight:v.videoHeight,paused:v.paused,currentTime:v.currentTime,hasArt:getComputedStyle(document.querySelector('.jx-shots')).display,posterAspect:document.querySelector('#jxPoster').dataset.aspect,toast:document.querySelector('#jxToast').textContent.trim()} })()`)
  await sleep(3400)
  report.playing = await evaluate(`(() => { const v=document.querySelector('.jx-result-video'); return {paused:v.paused,currentTime:v.currentTime,playerClass:document.querySelector('.jx-player').className,posterClass:document.querySelector('#jxPoster').className,chartTime:document.querySelector('.jx-player-time b').textContent} })()`)
  await shot('06-live-result.png')

  // Pause / resume and speed controls drive the real <video>.
  await evaluate(`document.querySelector('#jxPlayBtn').click()`)
  await sleep(300)
  const pausedAt = await evaluate(`({paused:document.querySelector('.jx-result-video').paused,time:document.querySelector('.jx-result-video').currentTime})`)
  await evaluate(`document.querySelector('#jxPlayBtn').click()`)
  await sleep(350)
  const resumed = await evaluate(`({paused:document.querySelector('.jx-result-video').paused,time:document.querySelector('.jx-result-video').currentTime})`)
  await evaluate(`document.querySelector('#jxSpeedBtn').click()`)
  report.videoControls = await evaluate(`({pausedAt:${JSON.stringify(pausedAt)},resumed:${JSON.stringify(resumed)},speedLabel:document.querySelector('#jxSpeedBtn').textContent,playbackRate:document.querySelector('.jx-result-video').playbackRate})`)

  // Laptop viewport sanity.
  await send('Emulation.setDeviceMetricsOverride', { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false })
  await sleep(600)
  report.laptop = await evaluate(`(() => { const r=document.querySelector('.jx-rail-scroll'); return {viewport:[innerWidth,innerHeight],railScroll:[r.scrollHeight,r.clientHeight],overflowX:document.documentElement.scrollWidth-innerWidth,footerBottom:Math.round(document.querySelector('.jx-rail-footer').getBoundingClientRect().bottom)} })()`)
  await shot('07-live-laptop-1366.png')

  // Real demo kit also ships two moving video clips for video beat-sync mode.
  await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false })
  await send('Page.navigate', { url: appUrl })
  await waitFor(`document.querySelector('.jx-brand-title') && ${ready}`, 30000, 'fresh page for video mode')
  await evaluate(`document.querySelector('[data-mode="video"]').click()`)
  await sleep(650)
  report.videoMode = await evaluate(`({activeMode:document.querySelector('.jx-mode-btn.is-active').textContent.trim(),sourceTitle:document.querySelector('.jx-source-path').textContent.trim(),sourceMeta:document.querySelector('.jx-source-meta b').textContent.trim(),footerMode:document.querySelector('.jx-summary-left').textContent.replace(/\\s+/g,' ').trim(),generateEnabled:!document.querySelector('#jxGenerateBtn').disabled})`)
  await shot('03-live-video-mode.png')
} catch (error) {
  report.failure = String(error?.stack || error)
  try { await shot('99-live-failure.png') } catch { /* noop */ }
} finally {
  console.log('REPORT ' + JSON.stringify(report, null, 2) + '\nEND_REPORT')
  try { await send('Browser.close') } catch { /* noop */ }
  await sleep(500)
  try { chrome.kill() } catch { /* noop */ }
  try { fs.rmSync(profile, { recursive: true, force: true, maxRetries: 4, retryDelay: 200 }) } catch { /* temp */ }
  ws.close()
  process.exit(report.failure ? 1 : 0)
}
