/** Production beat-player regression: pointer seeking and real-time progress on simulated + real-result playback. */
import { spawn } from 'node:child_process'
import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import { fileURLToPath } from 'node:url'
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..'); const outDir = path.join(root, 'docs', 'screenshots'); const base = 'http://127.0.0.1:8765'
const chrome = spawn(process.env.JX_CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--autoplay-policy=no-user-gesture-required', '--remote-debugging-port=9356', `--user-data-dir=${path.join(os.tmpdir(), `jx-v035-player-${Date.now()}`)}`, '--window-size=1600,1000', 'about:blank'], { stdio: 'ignore' })
const sleep = ms => new Promise(r => setTimeout(r, ms))
async function target() { for (let i = 0; i < 80; i++) { try { const p = (await (await fetch('http://127.0.0.1:9356/json/list')).json()).find(t => t.type === 'page'); if (p) return p } catch {} await sleep(150) } throw new Error('no chrome') }
const ws = new WebSocket((await target()).webSocketDebuggerUrl); await new Promise((r, j) => { ws.onopen = r; ws.onerror = j })
let seq = 1; const pending = new Map(); const exceptions = []
ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result) } else if (m.method === 'Runtime.exceptionThrown') exceptions.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text) }
const send = (method, params = {}) => new Promise((resolve, reject) => { const id = seq++; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })) })
async function evaluate(expression) { const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true, userGesture: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value }
async function waitFor(expression, timeout, label) { const t = Date.now(); while (Date.now() - t < timeout) { if (await evaluate(expression)) return; await sleep(130) } throw new Error('Timeout: ' + (label || expression)) }
async function shot(name) { const r = await send('Page.captureScreenshot', { format: 'png', fromSurface: true }); fs.writeFileSync(path.join(outDir, name), Buffer.from(r.data, 'base64')); console.log('SHOT', name) }
const state = () => evaluate(`(() => { const p=document.querySelector('.jx-progress'), fill=document.querySelector('.jx-progress-fill'), thumb=document.querySelector('.jx-progress-thumb'), v=document.querySelector('.jx-result-video'); const pr=p.getBoundingClientRect(), tr=fill.getBoundingClientRect(), fr=fill.parentElement.getBoundingClientRect(); return {label:document.querySelector('.jx-player-time b')?.textContent,total:document.querySelector('.jx-player-time span')?.textContent.trim(),cssVar:getComputedStyle(document.querySelector('.jx-player')).getPropertyValue('--jx-progress').trim(),fillWidth:Math.round(tr.width),trackWidth:Math.round(fr.width),fillPct:Math.round(tr.width/fr.width*100),thumbLeft:getComputedStyle(p).getPropertyValue('--jx-progress').trim(),progressRect:{x:Math.round(pr.x),y:Math.round(pr.y),w:Math.round(pr.width),h:Math.round(pr.height)},playerClass:document.querySelector('.jx-player')?.className,video:v?{paused:v.paused,currentTime:v.currentTime,duration:v.duration,readyState:v.readyState,src:v.getAttribute('src')}:null} })()`)
async function clickAt(ratio) { const p = await evaluate(`(() => { const r=document.querySelector('.jx-progress').getBoundingClientRect(); return {x:r.x+r.width*${ratio},y:r.y+r.height/2} })()`); await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: p.x, y: p.y, button: 'left', buttons: 1, clickCount: 1 }); await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: p.x, y: p.y, button: 'left', buttons: 0, clickCount: 1 }); await sleep(220) }
const report = { exceptions }
try {
  await send('Runtime.enable'); await send('Page.enable'); await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false }); await send('Page.navigate', { url: `${base}/` })
  await waitFor(`document.querySelector('.ref-runtime-card .ref-kv b')?.textContent.includes('RTX') && !!document.querySelector('.jx-progress')`, 30000, 'app ready'); await sleep(500)
  report.simInitial = await state(); await clickAt(.78); report.simClick78 = await state(); await clickAt(.22); report.simClick22 = await state()
  // Load an actual completed render from persisted history and test real video seeking/playback.
  await evaluate(`document.querySelector('.ref-history-tab').click()`); await waitFor(`!!document.querySelector('.jx-history-panel')`, 5000, 'history'); await sleep(350)
  report.historyRenderIds = await evaluate(`[...document.querySelectorAll('.jx-history-card.is-kind-render.is-clickable')].slice(0,3).map(c=>c.dataset.jobId)`)
  const targetId = report.historyRenderIds.includes('job_c86dcd68be33') ? 'job_c86dcd68be33' : report.historyRenderIds[0]
  await evaluate(`document.querySelector('.jx-history-card[data-job-id="${targetId}"]').click()`)
  await waitFor(`!!document.querySelector('.jx-result-video') && document.querySelector('.jx-result-video').readyState>=1`, 20000, 'result video'); await sleep(1100)
  report.videoLoaded = await state(); await shot('59-v035-player-before-seek.png')
  // Pause first so observed jumps come from the progress click, not autoplay.
  await evaluate(`(() => { const v=document.querySelector('.jx-result-video'); if(!v.paused) v.pause(); })()`); await sleep(250)
  report.videoPaused = await state(); await clickAt(.72); await sleep(250); report.videoClick72 = await state(); await shot('60-v035-player-after-seek.png'); await clickAt(.25); await sleep(250); report.videoClick25 = await state()
  // Resume from clicked position; frame clock must move the fill continuously.
  const beforePlay = await state(); await evaluate(`document.querySelector('.jx-play-btn').click()`); await sleep(1500); const afterPlay = await state(); report.videoPlay = { before: beforePlay, after: afterPlay, advancedMs: Math.round((afterPlay.video.currentTime - beforePlay.video.currentTime) * 1000), labelBefore: beforePlay.label, labelAfter: afterPlay.label, fillBefore: beforePlay.fillPct, fillAfter: afterPlay.fillPct }
  await shot('61-v035-player-playing.png')
} catch (error) { report.failure = String(error?.stack || error); try { await shot('99-v035-player-failure.png') } catch {} }
finally { console.log('REPORT ' + JSON.stringify(report, null, 2) + '\nEND_REPORT'); try { await send('Browser.close') } catch {}; await sleep(450); try { chrome.kill() } catch {}; ws.close(); process.exit(report.failure ? 1 : 0) }
