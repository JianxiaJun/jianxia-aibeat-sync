/** Real production test: choose 随机出片, render, verify shuffled per-shot LUT filters and mixed distribution. */
import { spawn } from 'node:child_process'
import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import { fileURLToPath } from 'node:url'
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..'); const outDir = path.join(root, 'docs', 'screenshots'); const base = 'http://127.0.0.1:8765'
const demoImages = fs.readdirSync(path.join(root, 'data', 'demo', 'images')).filter(n => /\.(png|jpg|jpeg|webp)$/i.test(n)).sort().map(n => path.join(root, 'data', 'demo', 'images', n))
const chrome = spawn(process.env.JX_CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--remote-debugging-port=9359', `--user-data-dir=${path.join(os.tmpdir(), `jx-v035-randomlut-${Date.now()}`)}`, '--window-size=1600,1000', 'about:blank'], { stdio: 'ignore' })
const sleep = ms => new Promise(r => setTimeout(r, ms))
async function target() { for (let i = 0; i < 80; i++) { try { const p = (await (await fetch('http://127.0.0.1:9359/json/list')).json()).find(t => t.type === 'page'); if (p) return p } catch {} await sleep(150) } throw new Error('no chrome') }
const ws = new WebSocket((await target()).webSocketDebuggerUrl); await new Promise((r, j) => { ws.onopen = r; ws.onerror = j })
let seq = 1; const pending = new Map(); const exceptions = []
ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result) } else if (m.method === 'Runtime.exceptionThrown') exceptions.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text) }
const send = (method, params = {}) => new Promise((resolve, reject) => { const id = seq++; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })) })
async function evaluate(expression) { const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true, userGesture: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value }
async function waitFor(expression, timeout, label) { const t = Date.now(); while (Date.now() - t < timeout) { if (await evaluate(expression)) return; await sleep(160) } throw new Error('Timeout: ' + (label || expression)) }
async function shot(name) { const r = await send('Page.captureScreenshot', { format: 'png', fromSurface: true }); fs.writeFileSync(path.join(outDir, name), Buffer.from(r.data, 'base64')); console.log('SHOT', name) }
const report = { exceptions }
try {
  await send('Runtime.enable'); await send('Page.enable'); await send('DOM.enable'); await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false }); await send('Page.navigate', { url: `${base}/` })
  await waitFor(`!!document.querySelector('.jx-beat-guide') && document.querySelector('.jx-audio-select')?.options.length > 1`, 30000, 'app ready')
  const audioId = await evaluate(`(() => { const s=document.querySelector('.jx-audio-select'); const o=[...s.options].find(o=>o.value==='aud_user_pure_accompaniment') || [...s.options].find(o=>o.value&&o.value!=='demo_luori_track'); return o?.value||'' })()`)
  await evaluate(`(() => { const s=document.querySelector('.jx-audio-select'); s.value=${JSON.stringify(audioId)}; s.dispatchEvent(new Event('change',{bubbles:true})) })()`)
  const doc = await send('DOM.getDocument', { depth: -1 }); const node = await send('DOM.querySelector', { nodeId: doc.root.nodeId, selector: 'input[type=file][multiple]:not([webkitdirectory])' }); await send('DOM.setFileInputFiles', { nodeId: node.nodeId, files: demoImages })
  await waitFor(`document.querySelector('.jx-analyzed')?.textContent.includes('已分析') && document.querySelector('.jx-source-meta')?.textContent.includes('6 张图片') && !document.querySelector('.jx-audio-select').disabled`, 45000, 'real inputs ready'); await sleep(450)
  await evaluate(`(() => { const s=document.querySelector('.v35-beat-controls > .jx-rail-scroll'); s.scrollTop=s.scrollHeight; })()`); await sleep(250)
  await evaluate(`document.querySelector('.jx-lut-btn').click()`); await waitFor(`getComputedStyle(document.querySelector('.jx-lut-menu')).display!=='none'`, 3000, 'lut menu'); await sleep(280)
  report.menu = await evaluate(`({options:[...document.querySelectorAll('.jx-lut-item')].map(b=>({name:b.querySelector('.jx-lut-item-name')?.textContent.trim(),code:b.querySelector('.jx-lut-item-code')?.textContent.trim(),selected:b.classList.contains('is-active')})),current:document.querySelector('.jx-lut-name')?.textContent.trim()})`)
  await shot('67-v035-lut-random-menu.png')
  await evaluate(`[...document.querySelectorAll('.jx-lut-item')].find(b=>b.textContent.includes('随机出片')).click()`); await sleep(350)
  report.selected = await evaluate(`({name:document.querySelector('.jx-lut-name')?.textContent.trim(),swatch:document.querySelector('.jx-lut-btn .jx-lut-swatch')?.getAttribute('style'),menuOpen:getComputedStyle(document.querySelector('.jx-lut-menu')).display!=='none',statusText:document.querySelector('.jx-track-meta')?.textContent.trim()})`); await shot('68-v035-lut-random-selected.png')
  await evaluate(`document.querySelector('#jxGenerateBtn').click()`)
  await waitFor(`!!document.querySelector('.jx-result-video') || !!document.querySelector('.jx-error-box')`, 300000, 'random-lut render'); await sleep(1000)
  const job = (await (await fetch(`${base}/api/v1/jobs?limit=1`)).json()).items[0]; const r = job.result || {}
  const fcPath = path.join(root, 'data', 'jobs', job.id, 'work', 'filter_complex.txt'); const fc = fs.existsSync(fcPath) ? fs.readFileSync(fcPath, 'utf8') : ''
  const assignments = r.lut_assignments || []
  report.render = { id: job.id, kind: job.kind, status: job.status, error: job.error, filename: r.filename, lut: r.lut, lutCounts: r.lut_counts, assignments, assignmentsLength: assignments.length, segments: r.segments, mediaUsed: r.media_used?.length, distinctAssigned: [...new Set(assignments)], firstTwelve: assignments.slice(0, 12), renderStrategy: r.render_strategy, renderSeconds: r.render_seconds, duration: r.duration, width: r.width, height: r.height, videoUrl: r.video_url, perShotLut3dFilters: (fc.match(/lut3d=file=/g) || []).length, expectedGradedShots: assignments.filter(x => x !== 'none').length, hasGlobalFinalGrade: /\[vfinalraw\]format=gbrp/.test(fc) }
  report.resultUi = await evaluate(`({hasVideo:!!document.querySelector('.jx-result-video'),guide:!!document.querySelector('.jx-beat-guide'),status:document.querySelector('.ref-statusbar .sb-state')?.textContent.trim()})`)
  if (r.video_url) { const head = await fetch(`${base}${r.video_url}`, { headers: { Range: 'bytes=0-1023' } }); report.outputHttp = { status: head.status, type: head.headers.get('content-type'), contentRange: head.headers.get('content-range') }; await head.body?.cancel() }
  await shot('69-v035-lut-random-result.png')
  await evaluate(`document.querySelector('.ref-history-tab').click()`); await waitFor(`!!document.querySelector('.jx-history-card')`, 6000, 'history'); await sleep(350); report.historyFoot = await evaluate(`document.querySelector('.jx-history-card .jx-history-foot span:last-child')?.textContent.replace(/\\s+/g,' ').trim()`)
} catch (error) { report.failure = String(error?.stack || error); try { await shot('99-v035-randomlut-failure.png') } catch {} }
finally { console.log('REPORT ' + JSON.stringify(report, null, 2) + '\nEND_REPORT'); try { await send('Browser.close') } catch {}; await sleep(450); try { chrome.kill() } catch {}; ws.close(); process.exit(report.failure ? 1 : 0) }
