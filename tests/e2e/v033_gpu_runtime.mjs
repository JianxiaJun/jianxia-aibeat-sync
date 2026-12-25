/** GPU runtime UI: live health telemetry, settings disclosure, real CUDA Demucs run through the vocal workspace. */
import { spawn } from 'node:child_process'
import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import { fileURLToPath } from 'node:url'
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..'); const outDir = path.join(root, 'docs', 'screenshots')
const chrome = spawn(process.env.JX_CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', ['--headless=new', '--disable-gpu', '--hide-scrollbars', `--remote-debugging-port=9347`, `--user-data-dir=${path.join(os.tmpdir(), `jx-v033-gpu-${Date.now()}`)}`, '--window-size=1600,1000', 'about:blank'], { stdio: 'ignore' })
const sleep = ms => new Promise(r => setTimeout(r, ms))
async function target() { for (let i = 0; i < 80; i++) { try { const p = (await (await fetch('http://127.0.0.1:9347/json/list')).json()).find(t => t.type === 'page'); if (p) return p } catch {} await sleep(150) } throw new Error('no chrome') }
const ws = new WebSocket((await target()).webSocketDebuggerUrl); await new Promise((r, j) => { ws.onopen = r; ws.onerror = j })
let seq = 1; const pending = new Map(); const exceptions = []
ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result) } else if (m.method === 'Runtime.exceptionThrown') exceptions.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text) }
const send = (method, params = {}) => new Promise((resolve, reject) => { const id = seq++; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })) })
async function evaluate(expression) { const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value }
async function waitFor(expression, timeout, label) { const t = Date.now(); while (Date.now() - t < timeout) { if (await evaluate(expression)) return; await sleep(150) } throw new Error('Timeout: ' + (label || expression)) }
async function shot(name) { const r = await send('Page.captureScreenshot', { format: 'png', fromSurface: true }); fs.writeFileSync(path.join(outDir, name), Buffer.from(r.data, 'base64')); console.log('SHOT', name) }
const report = { exceptions }
try {
  await send('Runtime.enable'); await send('Page.enable'); await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false }); await send('Page.navigate', { url: 'http://127.0.0.1:8765/' })
  await waitFor(`document.querySelector('.jx-brand-title') && document.querySelector('.jx-status-pill')?.textContent.includes('真实渲染') || document.querySelector('.jx-status-pill')?.textContent.includes('示例舞台')`, 30000, 'app ready')
  report.health = await (await fetch('http://127.0.0.1:8765/api/v1/health')).json()
  await evaluate(`document.querySelector('#jxSettingsBtn').click()`); await waitFor(`!!document.querySelector('.jx-settings-card')`, 5000, 'settings'); await sleep(500)
  report.settingsEngine = await evaluate(`[...document.querySelectorAll('.jx-engine-info > div')].map(e=>e.textContent.replace(/\\s+/g,' ').trim())`)
  await shot('31-v033-settings-gpu.png'); await evaluate(`document.querySelector('.jx-settings-done').click()`); await sleep(350)
  await evaluate(`[...document.querySelectorAll('.jx-nav-item')].find(b=>b.textContent.trim()==='人声分离').click()`)
  await waitFor(`!!document.querySelector('.jx-vocal .jx-tech-badge') && document.querySelector('.jx-vocal select')?.value === 'demo_luori_track'`, 12000, 'vocal page')
  await sleep(500); report.vocalBadge = await evaluate(`({badge:document.querySelector('.jx-vocal .jx-tech-badge').textContent.trim(),note:document.querySelector('.jx-vocal .jx-tool-note').textContent.replace(/\\s+/g,' ').trim()})`); await shot('32-v033-vocal-gpu-ready.png')
  const started = Date.now(); await evaluate(`document.querySelector('.jx-vocal .jx-module-primary').click()`)
  await waitFor(`!!document.querySelector('.jx-vocal .jx-stem-grid')`, 90000, 'GPU vocal result'); report.elapsedMs = Date.now() - started; await sleep(700)
  report.vocalResultUi = await evaluate(`({head:document.querySelector('.jx-vocal .jx-result-head p').textContent.replace(/\\s+/g,' ').trim(),players:[...document.querySelectorAll('.jx-vocal .jx-stem-card audio')].map(a=>a.getAttribute('src'))})`)
  const job = (await (await fetch('http://127.0.0.1:8765/api/v1/jobs?limit=1')).json()).items[0]; const r = job.result
  report.backendVocal = { id: job.id, status: job.status, engine: r.engine, device_used: r.device_used, device_name: r.device_name, inference_ms: r.inference_ms, elapsed_seconds: r.elapsed_seconds, fallback_reason: r.fallback_reason, vocals: r.vocals.url, segments: r.segments.length }
  await shot('33-v033-vocal-gpu-result.png')
} catch (error) { report.failure = String(error?.stack || error); try { await shot('99-v033-failure.png') } catch {} }
finally { console.log('REPORT ' + JSON.stringify(report, null, 2) + '\nEND_REPORT'); try { await send('Browser.close') } catch {}; await sleep(450); try { chrome.kill() } catch {}; ws.close(); process.exit(report.failure ? 1 : 0) }
