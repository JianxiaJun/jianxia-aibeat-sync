/** Production mixed image+video beat creation: UI switch, real FFmpeg render, history badge. */
import { spawn } from 'node:child_process'
import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import { fileURLToPath } from 'node:url'
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..'); const outDir = path.join(root, 'docs', 'screenshots'); const base = 'http://127.0.0.1:8765'
const demo = await (await fetch(`${base}/api/v1/demo/session`)).json(); const kindByName = new Map(demo.media.map(m => [m.filename, m.kind]))
const chrome = spawn(process.env.JX_CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--remote-debugging-port=9353', `--user-data-dir=${path.join(os.tmpdir(), `jx-v035-mixed-${Date.now()}`)}`, '--window-size=1600,1000', 'about:blank'], { stdio: 'ignore' })
const sleep = ms => new Promise(r => setTimeout(r, ms))
async function target() { for (let i = 0; i < 80; i++) { try { const p = (await (await fetch('http://127.0.0.1:9353/json/list')).json()).find(t => t.type === 'page'); if (p) return p } catch {} await sleep(150) } throw new Error('no chrome') }
const ws = new WebSocket((await target()).webSocketDebuggerUrl); await new Promise((r, j) => { ws.onopen = r; ws.onerror = j })
let seq = 1; const pending = new Map(); const exceptions = []
ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result) } else if (m.method === 'Runtime.exceptionThrown') exceptions.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text) }
const send = (method, params = {}) => new Promise((resolve, reject) => { const id = seq++; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })) })
async function evaluate(expression) { const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true, userGesture: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value }
async function waitFor(expression, timeout, label) { const t = Date.now(); while (Date.now() - t < timeout) { if (await evaluate(expression)) return; await sleep(180) } throw new Error('Timeout: ' + (label || expression)) }
async function shot(name) { const r = await send('Page.captureScreenshot', { format: 'png', fromSurface: true }); fs.writeFileSync(path.join(outDir, name), Buffer.from(r.data, 'base64')); console.log('SHOT', name) }
const report = { exceptions, demoMedia: { images: demo.media.filter(m => m.kind === 'image').length, videos: demo.media.filter(m => m.kind === 'video').length } }
try {
  await send('Runtime.enable'); await send('Page.enable'); await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false }); await send('Page.navigate', { url: `${base}/` })
  await waitFor(`document.querySelector('.ref-runtime-card .ref-kv b')?.textContent.includes('RTX') && document.querySelector('.jx-analyzed')?.textContent.includes('已分析')`, 30000, 'app ready')
  await evaluate(`document.querySelector('.jx-modern-disclosure').click()`); await waitFor(`getComputedStyle(document.querySelector('.jx-mode-btn[data-mode="mixed"]')).display!=='none'`, 3000, 'advanced open')
  report.modeButtons = await evaluate(`[...document.querySelectorAll('.jx-mode-btn')].map(b=>({mode:b.dataset.mode,text:b.textContent.trim()}))`)
  await evaluate(`document.querySelector('.jx-mode-btn[data-mode="mixed"]').click()`); await sleep(500)
  report.mixedUi = await evaluate(`(() => { const b=document.querySelector('.jx-mode-btn[data-mode="mixed"]'); return {active:b.classList.contains('is-active'),pressed:b.getAttribute('aria-pressed'),sourceMeta:document.querySelector('.jx-source-meta').textContent.replace(/\\s+/g,' ').trim(),footer:document.querySelector('.jx-summary-left').textContent.replace(/\\s+/g,' ').trim(),mediaAccept:document.querySelector('input[type=file][multiple]:not([webkitdirectory])')?.accept,sourceCardHeight:Math.round(document.querySelector('.jx-source-card').getBoundingClientRect().height)} })()`)
  await shot('50-v035-mixed-mode-ready.png')
  await evaluate(`document.querySelector('#jxGenerateBtn').click()`)
  await waitFor(`!!document.querySelector('.jx-result-video') || !!document.querySelector('.jx-error-box')`, 240000, 'mixed render finish')
  await sleep(900)
  const latest = (await (await fetch(`${base}/api/v1/jobs?limit=1`)).json()).items[0]
  const r = latest.result || {}
  const usedKinds = {}
  for (const name of r.media_used || []) { const k = kindByName.get(name) || 'unknown'; usedKinds[k] = (usedKinds[k] || 0) + 1 }
  report.renderJob = { id: latest.id, kind: latest.kind, status: latest.status, error: latest.error, mode: r.mode, mediaKinds: r.media_kinds, segments: r.segments, usedMediaKinds: usedKinds, uniqueMedia: [...new Set(r.media_used || [])], duration: r.duration, width: r.width, height: r.height, fps: r.fps, renderSeconds: r.render_seconds, videoUrl: r.video_url, renderStrategy: r.render_strategy }
  report.resultUi = await evaluate(`({videoSrc:document.querySelector('.jx-result-video')?.getAttribute('src')||null,error:document.querySelector('.jx-error-box')?.textContent.trim()||null,status:document.querySelector('.ref-stat-state')?.textContent.trim()||document.querySelector('.ref-statusbar .sb-state')?.textContent.trim()})`)
  await shot('51-v035-mixed-result.png')
  if (r.video_url) { const head = await fetch(`${base}${r.video_url}`, { headers: { Range: 'bytes=0-1023' } }); report.outputHttp = { status: head.status, type: head.headers.get('content-type'), contentRange: head.headers.get('content-range') }; await head.body?.cancel() }
  await evaluate(`document.querySelector('.ref-history-tab').click()`); await waitFor(`document.querySelectorAll('.jx-history-card').length>0`, 8000, 'history'); await sleep(450)
  report.historyFirst = await evaluate(`({id:document.querySelector('.jx-history-card')?.dataset.jobId,title:document.querySelector('.jx-history-card .jx-history-name')?.textContent.trim(),meta:document.querySelector('.jx-history-card .jx-history-meta')?.textContent.replace(/\\s+/g,' ').trim(),foot:document.querySelector('.jx-history-card .jx-history-foot span:last-child')?.textContent.replace(/\\s+/g,' ').trim(),clickable:document.querySelector('.jx-history-card')?.classList.contains('is-clickable')})`)
  await shot('52-v035-mixed-history.png')
} catch (error) { report.failure = String(error?.stack || error); try { await shot('99-v035-mixed-failure.png') } catch {} }
finally { console.log('REPORT ' + JSON.stringify(report, null, 2) + '\nEND_REPORT'); try { await send('Browser.close') } catch {}; await sleep(450); try { chrome.kill() } catch {}; ws.close(); process.exit(report.failure ? 1 : 0) }
