/**
 * v0.3 UI completion check: preferences dialog + localStorage persistence, FPS preference,
 * beat offset reaching the real render timeline, history rendering for every job kind.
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
const port = 9344
const profile = path.join(os.tmpdir(), `jx-v03-ui-${Date.now()}`)
const chrome = spawn(chromeExe, ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--autoplay-policy=no-user-gesture-required', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--window-size=1600,1000', 'about:blank'], { stdio: 'ignore' })
const sleep = ms => new Promise(r => setTimeout(r, ms))
async function findTarget() { for (let i = 0; i < 80; i++) { try { const p = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page'); if (p) return p } catch {} await sleep(150) } throw new Error('No Chrome target') }
const target = await findTarget()
const ws = new WebSocket(target.webSocketDebuggerUrl)
await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject })
let nextId = 1
const pending = new Map()
const exceptions = []
ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result) } else if (m.method === 'Runtime.exceptionThrown') exceptions.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text) }
const send = (method, params = {}) => new Promise((resolve, reject) => { const id = nextId++; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })) })
async function evaluate(expression) { const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value }
async function waitFor(expression, timeoutMs, label) { const start = Date.now(); while (Date.now() - start < timeoutMs) { if (await evaluate(expression)) return true; await sleep(160) } throw new Error(`Timeout: ${label || expression}`) }
async function shot(name) { const r = await send('Page.captureScreenshot', { format: 'png', fromSurface: true }); fs.writeFileSync(path.join(outDir, name), Buffer.from(r.data, 'base64')); console.log('SHOT', name) }
const setInput = (selector, value) => evaluate(`(() => { const el=document.querySelector(${JSON.stringify(selector)}); if(!el) throw new Error('input missing'); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(el, ${JSON.stringify(String(value))}); el.dispatchEvent(new Event('input',{bubbles:true})); el.dispatchEvent(new Event('change',{bubbles:true})); return el.value })()`)
const ready = `document.querySelector('.jx-brand-title') && !!document.querySelector('#jxGenerateBtn') && !document.querySelector('#jxGenerateBtn').disabled`
const report = { exceptions }
try {
  await send('Runtime.enable'); await send('Page.enable'); await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false })
  await send('Page.navigate', { url: appUrl })
  await waitFor(ready, 30000, 'ready')
  await evaluate(`document.querySelector('#jxSettingsBtn').click()`)
  await waitFor(`!!document.querySelector('.jx-settings-card')`, 5000, 'settings dialog')
  await sleep(400)
  report.settingsDefaults = await evaluate(`({fpsActive:document.querySelector('.jx-fps-choice button.is-active')?.textContent.replace(/\\s+/g,' ').trim(),themeActive:document.querySelector('.jx-theme-card.is-active')?.innerText.replace(/\\s+/g,' ').trim(),toggles:[...document.querySelectorAll('.jx-settings-toggle input')].map(i=>i.checked),engine:[...document.querySelectorAll('.jx-engine-info div')].map(e=>e.textContent.replace(/\\s+/g,' ').trim())})`)
  await shot('19-v03-settings-panel.png')

  // Switch to 24 FPS and light theme inside the real dialog; check persistence + DOM application.
  await evaluate(`document.querySelectorAll('.jx-fps-choice button')[0].click(); document.querySelector('.jx-theme-card.is-light').click()`)
  await sleep(450)
  report.afterSettings = await evaluate(`({fpsActive:document.querySelector('.jx-fps-choice button.is-active')?.textContent.replace(/\\s+/g,' ').trim(),theme:document.documentElement.dataset.theme,fpsLabel:document.querySelector('.jx-summary-left b').textContent,stored:JSON.parse(localStorage.getItem('jianxia.preferences.v1'))})`)
  // Toggle auto-open on then off to prove both switches write through.
  const switches = `document.querySelectorAll('.jx-settings-toggle input')`
  await evaluate(`${switches}[1].click()`)
  report.autoOpenOn = await evaluate(`JSON.parse(localStorage.getItem('jianxia.preferences.v1')).autoOpenOutputs`)
  await evaluate(`${switches}[1].click()`)
  await evaluate(`document.querySelector('.jx-theme-card.is-dark').click(); document.querySelector('.jx-settings-done').click()`)
  await sleep(450)

  // Reload: persisted 24 FPS must survive; dark theme was selected last.
  await send('Page.navigate', { url: appUrl })
  await waitFor(ready, 30000, 'reload with preferences')
  report.afterReload = await evaluate(`({theme:document.documentElement.dataset.theme,storedFps:JSON.parse(localStorage.getItem('jianxia.preferences.v1')).fps,summary:document.querySelector('.jx-summary-left b').textContent})`)

  // Beat offset control: set +0.18 s and render with preferred 24 FPS.
  await setInput('#jxBeatOffset', '0.18')
  await sleep(250)
  report.offsetUi = await evaluate(`({range:document.querySelector('#jxBeatOffset').value,label:document.querySelector('.jx-offset-row output').textContent,resetEnabled:!document.querySelector('.jx-offset-reset').disabled})`)
  await shot('20-v03-beat-offset.png')
  await evaluate(`document.querySelector('#jxGenerateBtn').click()`)
  await waitFor(`!!document.querySelector('.jx-result-video') && document.querySelector('.jx-status-pill').textContent.includes('成片已生成')`, 120000, 'real render with fps24 + offset')
  report.renderWithPrefs = await evaluate(`(() => { const v=document.querySelector('.jx-result-video'); return {src:v.getAttribute('src'),videoWidth:v.videoWidth,videoHeight:v.videoHeight,chip:[...document.querySelectorAll('.jx-spec-chip')].map(e=>e.textContent.trim()),status:document.querySelector('.jx-status-pill').textContent.trim()} })()`)
  const job = (await (await fetch('http://127.0.0.1:8765/api/v1/jobs?limit=1')).json()).items[0]
  report.backendJob = { id: job.id, fps: job.result?.fps, firstBoundary: job.result?.timeline?.boundaries?.[1], duration: job.result?.duration, width: job.result?.width, height: job.result?.height }

  // History must render every job kind without undefined/NaN and only video jobs are previewable.
  await evaluate(`[...document.querySelectorAll('.jx-nav-item')].find(b=>b.getAttribute('aria-label')==='历史记录').click()`)
  await waitFor(`document.querySelectorAll('.jx-history-card').length > 0`, 8000, 'history')
  await sleep(450)
  report.history = await evaluate(`({total:document.querySelectorAll('.jx-history-card').length,kinds:[...new Set([...document.querySelectorAll('.jx-history-card')].map(c=>[...c.classList].find(x=>x.startsWith('is-kind-'))))],previewable:document.querySelectorAll('.jx-history-card.is-clickable').length,badText:[...document.querySelectorAll('.jx-history-card')].filter(c=>/undefined|NaN/.test(c.innerText)).map(c=>c.innerText.replace(/\\s+/g,' ').trim().slice(0,120)),samples:[...document.querySelectorAll('.jx-history-card')].slice(0,10).map(c=>c.innerText.replace(/\\s+/g,' ').trim().slice(0,120))})`)
  await shot('21-v03-history-all-kinds.png')
  // Restore default fps30 for future manual testing (keep dialog actual).
  await evaluate(`document.querySelector('.jx-history-panel .jx-icon-btn').click(); document.querySelector('#jxSettingsBtn').click()`)
  await waitFor(`!!document.querySelector('.jx-settings-card')`, 4000, 'settings reopen')
  await evaluate(`document.querySelectorAll('.jx-fps-choice button')[2].click(); document.querySelector('.jx-settings-done').click()`)
  report.restored = await evaluate(`JSON.parse(localStorage.getItem('jianxia.preferences.v1'))`)
} catch (error) {
  report.failure = String(error?.stack || error)
  try { await shot('99-v03-ui-failure.png') } catch { /* noop */ }
} finally {
  console.log('REPORT ' + JSON.stringify(report, null, 2) + '\nEND_REPORT')
  try { await send('Browser.close') } catch {}
  await sleep(450); try { chrome.kill() } catch {}
  try { fs.rmSync(profile, { recursive: true, force: true, maxRetries: 4, retryDelay: 200 }) } catch {}
  ws.close(); process.exit(report.failure ? 1 : 0)
}
