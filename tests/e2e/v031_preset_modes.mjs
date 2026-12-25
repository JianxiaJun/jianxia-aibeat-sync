/** v0.3.1 rhythm presets: instant re-planning, automatic analysis, custom override, real pulse render. */
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const outDir = path.join(root, 'docs', 'screenshots')
const chromeExe = process.env.JX_CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe'
const appUrl = process.env.JX_APP_URL || 'http://127.0.0.1:8765/'
const port = 9345
const profile = path.join(os.tmpdir(), `jx-v031-presets-${Date.now()}`)
const chrome = spawn(chromeExe, ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--autoplay-policy=no-user-gesture-required', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--window-size=1600,1000', 'about:blank'], { stdio: 'ignore' })
const sleep = ms => new Promise(r => setTimeout(r, ms))
async function target() { for (let i = 0; i < 80; i++) { try { const p = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page'); if (p) return p } catch {} await sleep(150) } throw new Error('no chrome target') }
const ws = new WebSocket((await target()).webSocketDebuggerUrl)
await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject })
let seq = 1
const pending = new Map(); const exceptions = []
ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result) } else if (m.method === 'Runtime.exceptionThrown') exceptions.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text) }
const send = (method, params = {}) => new Promise((resolve, reject) => { const id = seq++; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })) })
async function evaluate(expression) { const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value }
async function waitFor(expression, timeout, label) { const t = Date.now(); while (Date.now() - t < timeout) { if (await evaluate(expression)) return; await sleep(140) } throw new Error(`Timeout: ${label || expression}`) }
async function shot(name) { const r = await send('Page.captureScreenshot', { format: 'png', fromSurface: true }); fs.writeFileSync(path.join(outDir, name), Buffer.from(r.data, 'base64')); console.log('SHOT', name) }
const clickPreset = id => evaluate(`document.querySelector('[data-preset="${id}"]').click()`)
const railState = () => evaluate(`({active:document.querySelector('.jx-preset-card.is-active')?.dataset.preset,summary:document.querySelector('.jx-preset-summary').textContent.trim(),detect:[...document.querySelectorAll('[aria-label="节拍检测模式"] button')].find(b=>b.classList.contains('is-active'))?.textContent.trim(),transition:[...document.querySelectorAll('.jx-trans-btn')].find(b=>b.classList.contains('is-active'))?.textContent.trim(),sort:[...document.querySelectorAll('[aria-label="素材排序"] button')].find(b=>b.classList.contains('is-active'))?.textContent.trim(),threshold:document.querySelector('#jxChart')?document.querySelector('.jx-info-pill.is-threshold')?.textContent.replace(/\\s+/g,' ').trim():null,cuts:document.querySelector('.jx-info-pill.is-cuts')?.textContent.replace(/\\s+/g,' ').trim(),float:document.querySelector('.jx-float-label')?.textContent.trim(),pill:document.querySelector('.jx-status-pill')?.textContent.trim()})`)
const report = { exceptions }
try {
  await send('Runtime.enable'); await send('Page.enable'); await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false })
  await send('Page.navigate', { url: appUrl })
  await waitFor(`document.querySelector('.jx-brand-title') && document.querySelectorAll('.jx-preset-card').length === 5 && document.querySelector('.jx-status-pill') && !document.querySelector('#jxGenerateBtn').disabled`, 30000, 'app and presets ready')
  report.presets = await evaluate(`[...document.querySelectorAll('.jx-preset-card')].map(b=>({id:b.dataset.preset,label:b.querySelector('b').textContent,tag:b.querySelector('em').textContent,disabled:b.disabled}))`)
  report.classic = await railState(); await shot('22-v031-preset-classic.png')

  const tStrong = Date.now(); await clickPreset('strong')
  await waitFor(`document.querySelector('.jx-preset-card.is-active')?.dataset.preset === 'strong' && !document.querySelector('.jx-preset-summary').textContent.includes('正在聆听') && !document.querySelector('#jxGenerateBtn').disabled`, 30000, 'strong analysis')
  report.strong = { ...(await railState()), elapsedMs: Date.now() - tStrong }

  const tPulse = Date.now(); await clickPreset('pulse')
  await waitFor(`document.querySelector('.jx-preset-card.is-active')?.dataset.preset === 'pulse' && document.querySelector('.jx-preset-summary').textContent.includes('每拍一切')`, 3000, 'pulse immediate plan')
  await sleep(350)
  report.pulse = { ...(await railState()), elapsedMs: Date.now() - tPulse }; await shot('23-v031-pulse-preset.png')

  const tSoft = Date.now(); await clickPreset('soft')
  await waitFor(`document.querySelector('.jx-preset-card.is-active')?.dataset.preset === 'soft'`, 3000, 'soft plan')
  await sleep(300); report.soft = { ...(await railState()), elapsedMs: Date.now() - tSoft }

  await clickPreset('classic')
  await waitFor(`document.querySelector('.jx-preset-card.is-active')?.dataset.preset === 'classic' && !document.querySelector('.jx-preset-summary').textContent.includes('正在聆听') && !document.querySelector('#jxGenerateBtn').disabled`, 30000, 'classic restore')
  report.classicRestored = await railState()

  // Manual tweak from pulse must switch active badge to custom but preserve the pulse plan.
  await clickPreset('pulse'); await sleep(250)
  await evaluate(`(() => { const el=document.querySelector('#jxBeatOffset'); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(el,'0.05'); el.dispatchEvent(new Event('input',{bubbles:true})); return el.value })()`)
  await sleep(350); report.customOverride = await railState()
  await clickPreset('pulse'); await sleep(350); report.pulseReapplied = await railState()
  await shot('24-v031-pulse-ready.png')

  // Generate for real via the button: 24s demo audio + six demo images through chunked hard-cut renderer.
  const tRender = Date.now(); await evaluate(`document.querySelector('#jxGenerateBtn').click()`)
  await waitFor(`!!document.querySelector('.jx-result-video') && document.querySelector('.jx-status-pill')?.textContent.includes('成片已生成')`, 120000, 'pulse render result')
  await sleep(800)
  report.renderUi = await evaluate(`(() => { const v=document.querySelector('.jx-result-video'); return {src:v.getAttribute('src'),videoWidth:v.videoWidth,videoHeight:v.videoHeight,duration:v.duration,status:document.querySelector('.jx-status-pill').textContent.trim(),chips:[...document.querySelectorAll('.jx-spec-chip')].map(e=>e.textContent.trim())} })()`)
  report.renderElapsedMs = Date.now() - tRender
  const latest = (await (await fetch('http://127.0.0.1:8765/api/v1/jobs?limit=1')).json()).items[0]
  report.backend = { id: latest.id, status: latest.status, result: latest.result ? { rhythm_mode: latest.result.rhythm_mode, beat_preset: latest.result.beat_preset, pulse_step: latest.result.pulse_step, render_strategy: latest.result.render_strategy, hard_cut: latest.result.hard_cut, chunks_rendered: latest.result.chunks_rendered, segments: latest.result.segments, cuts_used: latest.result.cuts_used, duration: latest.result.duration, fps: latest.result.fps, transition_requested: latest.result.transition_requested, limited: latest.result.limited, first_boundaries: latest.result.timeline.boundaries.slice(0, 9) } : null }
  await shot('25-v031-pulse-result.png')
} catch (error) {
  report.failure = String(error?.stack || error)
  try { await shot('99-v031-failure.png') } catch {}
} finally {
  console.log('REPORT ' + JSON.stringify(report, null, 2) + '\nEND_REPORT')
  try { await send('Browser.close') } catch {}; await sleep(450); try { chrome.kill() } catch {}
  try { fs.rmSync(profile, { recursive: true, force: true, maxRetries: 4, retryDelay: 200 }) } catch {}
  ws.close(); process.exit(report.failure ? 1 : 0)
}
