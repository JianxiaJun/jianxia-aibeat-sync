/** v0.3.2 pulse texture options: hard / random accent / random light / full random / fixed + duration + real mixed render. */
import { spawn } from 'node:child_process'
import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import { fileURLToPath } from 'node:url'
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..'); const outDir = path.join(root, 'docs', 'screenshots')
const chromeExe = process.env.JX_CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe'; const port = 9346
const profile = path.join(os.tmpdir(), `jx-v032-textures-${Date.now()}`)
const chrome = spawn(chromeExe, ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--autoplay-policy=no-user-gesture-required', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--window-size=1600,1000', 'about:blank'], { stdio: 'ignore' })
const sleep = ms => new Promise(r => setTimeout(r, ms))
async function target() { for (let i = 0; i < 80; i++) { try { const p = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page'); if (p) return p } catch {} await sleep(150) } throw new Error('no chrome target') }
const ws = new WebSocket((await target()).webSocketDebuggerUrl); await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject })
let seq = 1; const pending = new Map(); const exceptions = []
ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result) } else if (m.method === 'Runtime.exceptionThrown') exceptions.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text) }
const send = (method, params = {}) => new Promise((resolve, reject) => { const id = seq++; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })) })
async function evaluate(expression) { const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value }
async function waitFor(expression, timeout, label) { const t = Date.now(); while (Date.now() - t < timeout) { if (await evaluate(expression)) return; await sleep(140) } throw new Error(`Timeout: ${label || expression}`) }
async function shot(name) { const r = await send('Page.captureScreenshot', { format: 'png', fromSurface: true }); fs.writeFileSync(path.join(outDir, name), Buffer.from(r.data, 'base64')); console.log('SHOT', name) }
const clickTexture = id => evaluate(`document.querySelector('[data-texture="${id}"]').click()`)
const state = () => evaluate(`({preset:document.querySelector('.jx-preset-card.is-active')?.dataset.preset,texture:document.querySelector('.jx-texture-btn.is-active')?.dataset.texture,summary:document.querySelector('.jx-preset-summary')?.textContent.trim(),duration:document.querySelector('.jx-pulse-duration .jx-chip.is-active')?.textContent.replace(/\\s+/g,' ').trim(),fixed:[...document.querySelectorAll('.jx-fixed-effects .jx-chip.is-active')].map(e=>e.textContent.trim()),textureButtons:[...document.querySelectorAll('.jx-texture-btn')].map(e=>e.textContent.replace(/\\s+/g,' ').trim()),oldTransitionsVisible:document.querySelectorAll('.jx-transitions').length})`)
const report = { exceptions }
try {
  await send('Runtime.enable'); await send('Page.enable'); await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false })
  await send('Page.navigate', { url: 'http://127.0.0.1:8765/' })
  await waitFor(`document.querySelectorAll('.jx-preset-card').length === 5 && document.querySelector('.jx-status-pill') && !document.querySelector('#jxGenerateBtn').disabled`, 30000, 'ready')
  await evaluate(`document.querySelector('[data-preset="pulse"]').click()`); await waitFor(`document.querySelector('.jx-preset-card.is-active')?.dataset.preset === 'pulse' && !!document.querySelector('.jx-texture-btn')`, 5000, 'pulse texture controls')
  await sleep(500); report.hard = await state(); await shot('27-v032-pulse-hard-controls.png')
  for (const id of ['accent', 'light', 'full', 'fixed']) { await clickTexture(id); await sleep(300); report[id] = await state() }
  // Fixed effect selector and duration presets under the pulse preset.
  await evaluate(`[...document.querySelectorAll('.jx-fixed-effects .jx-chip')].find(b=>b.textContent.trim()==='放大').click()`); await sleep(250)
  await evaluate(`document.querySelectorAll('.jx-pulse-duration .jx-chip')[0].click()`); await sleep(300); report.fixedZoomLight = await state(); await shot('28-v032-pulse-fixed-controls.png')

  // Manual offset gives custom badge but keeps pulse texture controls + chosen texture.
  await evaluate(`(() => { const el=document.querySelector('#jxBeatOffset'); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(el,'0.05'); el.dispatchEvent(new Event('input',{bubbles:true})); return el.value })()`); await sleep(300)
  report.customKeepsTexture = await state()
  // Reproject with recommended accent texture for a real mixed hard-cut/xfade render.
  await evaluate(`document.querySelector('[data-preset="pulse"]').click()`); await sleep(350); await clickTexture('accent'); await sleep(350); report.accentReady = await state(); await shot('29-v032-accent-ready.png')
  const started = Date.now(); await evaluate(`document.querySelector('#jxGenerateBtn').click()`)
  await waitFor(`!!document.querySelector('.jx-result-video') && document.querySelector('.jx-status-pill')?.textContent.includes('成片已生成')`, 150000, 'mixed accent render')
  await sleep(700); report.elapsedMs = Date.now() - started
  report.renderUi = await evaluate(`(() => { const v=document.querySelector('.jx-result-video'); return {src:v.getAttribute('src'),duration:v.duration,width:v.videoWidth,height:v.videoHeight,status:document.querySelector('.jx-status-pill').textContent.trim(),summary:document.querySelector('.jx-preset-summary').textContent.trim()} })()`)
  const job = (await (await fetch('http://127.0.0.1:8765/api/v1/jobs?limit=1')).json()).items[0]; const r = job.result
  const tr = r.timeline.transitions; report.backend = { id: job.id, status: job.status, strategy: r.render_strategy, texture: r.pulse_transition_mode, hardCut: r.hard_cut, segments: r.segments, cuts: r.cuts_used, xfades: r.xfade_count, chunks: r.chunks_rendered, duration: r.duration, hardBoundaries: tr.filter(t=>t.duration===0).length, effectCounts: tr.filter(t=>t.duration>0).reduce((a,t)=>(a[t.effect]=(a[t.effect]||0)+1,a),{}), durations: [...new Set(tr.filter(t=>t.duration>0).map(t=>t.duration))] }
  await shot('30-v032-accent-result.png')
} catch (error) { report.failure = String(error?.stack || error); try { await shot('99-v032-failure.png') } catch {} }
finally { console.log('REPORT ' + JSON.stringify(report, null, 2) + '\nEND_REPORT'); try { await send('Browser.close') } catch {}; await sleep(450); try { chrome.kill() } catch {}; try { fs.rmSync(profile, { recursive: true, force: true, maxRetries: 4, retryDelay: 200 }) } catch {}; ws.close(); process.exit(report.failure ? 1 : 0) }
