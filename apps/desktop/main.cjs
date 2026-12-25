/**
 * 剑侠AI卡点工具 · Electron desktop shell
 * Owns the frameless native window and the lifecycle of the local Python engine.
 * Source checkouts run from <project>/.venv. Packaged installs use the adjacent runtime.
 */
const { app, BrowserWindow, dialog, ipcMain, shell, Notification, Menu, Tray, nativeImage } = require('electron')
const { spawn, execFileSync } = require('node:child_process')
const fs = require('node:fs')
const net = require('node:net')
const path = require('node:path')
const brandLock = require('./brand-lock.cjs')
const desktopPrefs = require('./desktop-prefs.cjs')

const APP_DIR = __dirname
const PACKAGED = app.isPackaged
const INSTALL_ROOT = PACKAGED ? path.dirname(process.execPath) : (process.env.JIANXIA_HOME ? path.resolve(process.env.JIANXIA_HOME) : path.resolve(APP_DIR, '..', '..'))
const PROJECT_ROOT = INSTALL_ROOT
const DEV_URL = PACKAGED ? '' : (process.env.JX_DESKTOP_DEV_URL || '')
const DATA_DIR = process.env.JIANXIA_DATA_DIR ? path.resolve(process.env.JIANXIA_DATA_DIR) : path.join(PROJECT_ROOT, 'data')
const OUTPUTS_DIR = path.join(DATA_DIR, 'outputs')
const LOG_DIR = path.join(DATA_DIR, 'logs')
const ICON = path.join(APP_DIR, 'assets', 'jianxia-mark.png')
const WEB_DIST_INDEX = PACKAGED
  ? path.join(INSTALL_ROOT, 'updates', 'ui', 'index.html')
  : path.join(PROJECT_ROOT, 'apps', 'web', 'dist', 'index.html')

let mainWindow = null
let miniWindow = null
let miniPinned = true
let engineChild = null
let engineReused = false
let enginePort = 8765
let engineLog = ''
let webBuildWatcher = null
let webReloadTimer = null
let logStream = null
let quitting = false
let tray = null
let engineWatchTimer = null
let engineGone = false
let reusedEnginePid = null

function appendLog(line) {
  engineLog = (engineLog + line + '\n').slice(-6000)
  if (logStream) logStream.write(`[${new Date().toISOString()}] ${line}\n`)
}

function packagedPath(...parts) {
  return path.join(INSTALL_ROOT, ...parts)
}

function resolvePython() {
  const candidates = PACKAGED
    ? [process.env.JIANXIA_PYTHON, packagedPath('resources', 'python', 'python.exe')]
    : [
        process.env.JIANXIA_PYTHON,
        path.join(PROJECT_ROOT, '.venv', 'Scripts', 'python.exe'),
        path.join(PROJECT_ROOT, 'python', 'python.exe'),
      ]
  return candidates.filter(Boolean).find(p => fs.existsSync(p)) || null
}

function probePort(port) {
  return new Promise(resolve => {
    const socket = net.createConnection({ host: '127.0.0.1', port })
    const done = value => { socket.destroy(); resolve(value) }
    socket.setTimeout(350)
    socket.once('connect', () => done('busy'))
    socket.once('timeout', () => done('free'))
    socket.once('error', () => done('free'))
  })
}

async function health(port) {
  try {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 1200)
    const response = await fetch(`http://127.0.0.1:${port}/api/v1/health`, { signal: controller.signal })
    clearTimeout(timer)
    if (!response.ok) return null
    const data = await response.json()
    return data?.brand === '剑侠AI卡点工具' ? data : null
  } catch {
    return null
  }
}

async function pickPort() {
  const preferred = Number(process.env.JIANXIA_DESKTOP_PORT || 8765)
  const existing = await health(preferred)
  if (existing) return { port: preferred, reuse: true }
  if (await probePort(preferred) === 'free') return { port: preferred, reuse: false }
  return await new Promise((resolve, reject) => {
    const server = net.createServer()
    server.once('error', reject)
    server.listen(0, '127.0.0.1', () => {
      const port = server.address().port
      server.close(() => resolve({ port, reuse: false }))
    })
  })
}

function preparePackagedRuntime() {
  if (!PACKAGED) return
  fs.mkdirSync(DATA_DIR, { recursive: true })
  brandLock.verify(INSTALL_ROOT, APP_DIR)
  brandLock.openUi(INSTALL_ROOT, APP_DIR)
}

function engineEnv(enginePortValue) {
  const env = {
    ...process.env,
    PYTHONUTF8: '1',
    PYTHONUNBUFFERED: '1',
    PYTHONNOUSERSITE: '1',
    JIANXIA_PORT: String(enginePortValue),
    JIANXIA_WARMUP: process.env.JIANXIA_WARMUP || '1',
    JIANXIA_DATA_DIR: DATA_DIR,
    JIANXIA_PROJECT_ROOT: PROJECT_ROOT,
  }
  if (PACKAGED) {
    const pythonHome = packagedPath('resources', 'python')
    const ffmpegDir = packagedPath('resources', 'ffmpeg')
    env.PYTHONHOME = pythonHome
    env.PYTHONPATH = packagedPath('resources', 'engine')
    env.JIANXIA_WEB_DIST = packagedPath('updates', 'ui')
    env.JIANXIA_MODELS_DIR = packagedPath('resources', 'models')
    env.JIANXIA_LUTS_DIR = packagedPath('resources', 'luts')
    env.JIANXIA_FFMPEG = path.join(ffmpegDir, 'ffmpeg.exe')
    env.JIANXIA_FFPROBE = path.join(ffmpegDir, 'ffprobe.exe')
    env.PATH = `${pythonHome};${path.join(pythonHome, 'DLLs')};${ffmpegDir};${env.PATH || ''}`
  } else {
    env.PYTHONPATH = fs.existsSync(path.join(PROJECT_ROOT, 'services', 'engine'))
      ? path.join(PROJECT_ROOT, 'services', 'engine')
      : path.join(process.resourcesPath || '', 'jianxia-runtime')
  }
  return env
}

async function startEngine() {
  const chosen = await pickPort()
  enginePort = chosen.port
  engineReused = chosen.reuse
  if (engineReused) {
    reusedEnginePid = listeningPid(enginePort)
    appendLog(`reusing engine · port ${enginePort} · pid ${reusedEnginePid || 'unknown'}`)
    return enginePort
  }

  const python = resolvePython()
  if (!python) {
    throw new Error(PACKAGED
      ? `找不到安装目录中的 Python 引擎运行时。\n查找目录：${INSTALL_ROOT}`
      : `找不到本地 Python 引擎运行时。\n请先运行 scripts\\bootstrap.ps1，或设置 JIANXIA_PYTHON 指向 .venv\\Scripts\\python.exe。\n查找目录：${PROJECT_ROOT}`)
  }
  fs.mkdirSync(LOG_DIR, { recursive: true })
  logStream = fs.createWriteStream(path.join(LOG_DIR, 'desktop-engine.log'), { flags: 'a' })
  const env = engineEnv(enginePort)
  appendLog(`spawning engine · ${python} · port ${enginePort}`)
  engineChild = spawn(python, ['-m', 'jianxia', '--no-browser', '--port', String(enginePort)], {
    cwd: PROJECT_ROOT,
    env,
    windowsHide: true,
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  engineChild.stdout.on('data', chunk => appendLog(chunk.toString('utf8').trimEnd()))
  engineChild.stderr.on('data', chunk => appendLog(chunk.toString('utf8').trimEnd()))
  engineChild.once('exit', (code, signal) => {
    appendLog(`engine exited code=${code} signal=${signal || ''}`)
    notifyEngineExit(code)
  })

  const deadline = Date.now() + 60000
  while (Date.now() < deadline) {
    const info = await health(enginePort)
    if (info) {
      appendLog(`engine ready · v${info.version} · ${info.beat_model?.name || 'beat-model'}`)
      return enginePort
    }
    if (engineChild.exitCode !== null) break
    await new Promise(resolve => setTimeout(resolve, 250))
  }
  throw new Error(`本地引擎启动失败或超时。\n最近日志：\n${engineLog.slice(-1400)}`)
}

function listeningPid(port) {
  if (process.platform !== 'win32') return null
  try {
    const out = execFileSync('netstat', ['-ano', '-p', 'tcp'], { encoding: 'utf8', windowsHide: true })
    const pattern = new RegExp(`(?:127\\.0\\.0\\.1|0\\.0\\.0\\.0|\\[::1\\]|\\[::\\]):${port}\\s+\\S+\\s+LISTENING\\s+(\\d+)`, 'i')
    const match = out.match(pattern)
    return match ? Number(match[1]) : null
  } catch {
    return null
  }
}

function windowsParentPid(pid) {
  try {
    const out = execFileSync('powershell.exe', ['-NoProfile', '-Command', `(Get-CimInstance Win32_Process -Filter 'ProcessId=${Number(pid)}').ParentProcessId`], { encoding: 'utf8', windowsHide: true })
    const value = Number(String(out).trim())
    return Number.isFinite(value) && value > 0 ? value : null
  } catch {
    return null
  }
}

function windowsProcessName(pid) {
  try {
    const out = execFileSync('powershell.exe', ['-NoProfile', '-Command', `(Get-Process -Id ${Number(pid)} -ErrorAction Stop).ProcessName`], { encoding: 'utf8', windowsHide: true })
    return String(out).trim().toLowerCase()
  } catch {
    return ''
  }
}

function killProcessTree(pid) {
  if (!pid) return
  if (process.platform === 'win32') {
    try { execFileSync('taskkill', ['/pid', String(pid), '/t', '/f'], { windowsHide: true, stdio: 'ignore' }) } catch { /* already gone */ }
    return
  }
  try { process.kill(pid, 'SIGTERM') } catch { /* noop */ }
}

function notifyEngineExit(code) {
  if (quitting || engineGone) return
  engineGone = true
  appendLog(`engine unavailable code=${code ?? ''}`)
  if (mainWindow && mainWindow.isDestroyed() === false) {
    mainWindow.webContents.send('jx:engine-exited', { code: code ?? null })
  }
}

function watchEngineHealth() {
  if (engineWatchTimer) return
  engineWatchTimer = setInterval(async () => {
    if (quitting || engineGone) return
    const info = await health(enginePort)
    if (!info) notifyEngineExit(null)
  }, 2000)
}

function stopEngine() {
  try { logStream?.end() } catch { /* noop */ }
  logStream = null
  if (engineWatchTimer) { clearInterval(engineWatchTimer); engineWatchTimer = null }
  if (engineChild && engineChild.pid) {
    const pid = engineChild.pid
    engineChild = null
    killProcessTree(pid)
    return
  }
  if (!engineReused) return
  const listener = reusedEnginePid || listeningPid(enginePort)
  reusedEnginePid = null
  engineReused = false
  if (!listener) return
  const parent = windowsParentPid(listener)
  const parentName = parent ? windowsProcessName(parent) : ''
  const target = parentName.includes('python') ? parent : listener
  try {
    fs.mkdirSync(LOG_DIR, { recursive: true })
    fs.appendFileSync(path.join(LOG_DIR, 'desktop-engine.log'), `[${new Date().toISOString()}] stopping reused engine pid=${target} listener=${listener}\n`)
  } catch { /* noop */ }
  killProcessTree(target)
}

function registerIpc() {
  ipcMain.handle('jx:dialog:pick-folder', async () => {
    if (!mainWindow) return null
    const result = await dialog.showOpenDialog(mainWindow, { title: trayText('选择图片或视频素材文件夹', 'Choose an image or video folder'), properties: ['openDirectory'] })
    return result.canceled || !result.filePaths.length ? null : result.filePaths[0]
  })
  ipcMain.handle('jx:shell:open-outputs', async () => {
    try {
      fs.mkdirSync(OUTPUTS_DIR, { recursive: true })
      const error = await shell.openPath(OUTPUTS_DIR)
      return error ? { ok: false, error } : { ok: true, path: OUTPUTS_DIR }
    } catch (error) {
      return { ok: false, error: String(error) }
    }
  })
  ipcMain.handle('jx:shell:show-output', async (_event, relativeOutput) => {
    try {
      const target = path.join(OUTPUTS_DIR, path.basename(String(relativeOutput || '')))
      if (!fs.existsSync(target)) return false
      shell.showItemInFolder(target)
      return true
    } catch { return false }
  })
  ipcMain.handle('jx:notify', async (_event, payload) => {
    try {
      if (!Notification.isSupported()) return false
      new Notification({ title: String(payload?.title || '剑侠AI卡点工具'), body: String(payload?.body || ''), icon: ICON }).show()
      return true
    } catch { return false }
  })
  ipcMain.on('jx:window:minimize', () => mainWindow?.minimize())
  ipcMain.on('jx:window:toggle-maximize', () => {
    if (!mainWindow) return
    if (mainWindow.isMaximized()) mainWindow.unmaximize(); else mainWindow.maximize()
  })
  ipcMain.on('jx:window:close', () => mainWindow?.close())
  ipcMain.handle('jx:desktop:prefs', () => desktopPrefs.readPrefs(DATA_DIR))
  ipcMain.handle('jx:desktop:set-tray', (_event, enabled) => {
    const next = desktopPrefs.writePrefs(DATA_DIR, { tray: Boolean(enabled) })
    return next
  })
  ipcMain.handle('jx:desktop:set-autostart', (_event, enabled) => setLaunchWithWindows(Boolean(enabled)))
  ipcMain.handle('jx:desktop:set-lang', (_event, lang) => {
    const next = desktopPrefs.writePrefs(DATA_DIR, { lang: lang === 'en' ? 'en' : 'zh-CN' })
    applyTrayMenu()
    return next
  })
  ipcMain.handle('jx:mini:open', async (_event, payload) => {
    try {
      const base = new URL(desktopUrl())
      const sourceUrl = new URL(String(payload?.src || ''), base)
      if (!['127.0.0.1', 'localhost'].includes(sourceUrl.hostname)) return false
      const sourceWidth = Math.max(1, Number(payload?.width) || 1080)
      const sourceHeight = Math.max(1, Number(payload?.height) || 1920)
      const aspect = Math.max(0.4, Math.min(2.4, sourceWidth / sourceHeight))
      const width = aspect >= 1 ? 600 : 380
      const height = Math.max(300, Math.min(820, Math.round(width / aspect) + 66))
      const title = String(payload?.title || '剑侠AI卡点工具 · 小窗播放')
      const url = new URL(desktopUrl())
      url.searchParams.set('mini_player', '1')
      url.searchParams.set('src', sourceUrl.href)
      url.searchParams.set('title', title)
      if (miniWindow && !miniWindow.isDestroyed()) {
        miniWindow.setTitle(title)
        miniWindow.setSize(width, height)
        await miniWindow.loadURL(url.toString())
        miniWindow.show()
        miniWindow.focus()
        return true
      }
      const mini = new BrowserWindow({
        width, height, minWidth: 300, minHeight: 260, show: false, frame: false,
        alwaysOnTop: true, resizable: true, minimizable: true, maximizable: false,
        skipTaskbar: false, backgroundColor: '#080b12', title, icon: ICON,
        webPreferences: { preload: path.join(APP_DIR, 'preload.cjs'), contextIsolation: true, nodeIntegration: false, sandbox: false, spellcheck: false },
      })
      miniWindow = mini; miniPinned = true; mini.setMenuBarVisibility(false); mini.setAlwaysOnTop(true, 'floating')
      mini.once('ready-to-show', () => { if (!mini.isDestroyed()) { mini.show(); mini.focus() } })
      mini.on('closed', () => {
        if (miniWindow === mini) miniWindow = null
        if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('jx:mini:closed')
      })
      await mini.loadURL(url.toString())
      return true
    } catch (error) { appendLog(`mini player failed: ${error}`); return false }
  })
  ipcMain.on('jx:mini:close', () => { if (miniWindow && !miniWindow.isDestroyed()) miniWindow.close() })
  ipcMain.handle('jx:mini:toggle-top', () => {
    if (!miniWindow || miniWindow.isDestroyed()) return false
    miniPinned = !miniPinned; miniWindow.setAlwaysOnTop(miniPinned, 'floating'); return miniPinned
  })
}

async function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1500,
    height: 950,
    minWidth: 1160,
    minHeight: 700,
    show: false,
    frame: false,
    backgroundColor: '#0d0f14',
    title: '剑侠AI卡点工具',
    icon: ICON,
    webPreferences: {
      preload: path.join(APP_DIR, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
      spellcheck: false,
    },
  })
  mainWindow.setMenuBarVisibility(false)
  mainWindow.once('ready-to-show', () => { mainWindow?.show() })
  mainWindow.on('maximize', () => mainWindow?.webContents.send('jx:window:maximized', true))
  mainWindow.on('unmaximize', () => mainWindow?.webContents.send('jx:window:maximized', false))
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//i.test(url)) shell.openExternal(url)
    return { action: 'deny' }
  })
  mainWindow.on('close', (event) => {
    if (quitting || !desktopPrefs.readPrefs(DATA_DIR).tray) return
    event.preventDefault()
    hideMainToTray()
  })
  mainWindow.on('closed', () => { mainWindow = null })
  await loadDesktopWindow()
  watchWebBuild()
}

function showMainWindow() {
  if (!mainWindow || mainWindow.isDestroyed()) return
  if (mainWindow.isMinimized()) mainWindow.restore()
  mainWindow.show()
  mainWindow.focus()
}

function hideMainToTray() {
  if (!mainWindow || mainWindow.isDestroyed()) return
  mainWindow.hide()
}

function destroyTray() {
  if (!tray) return
  try { tray.destroy() } catch { /* noop */ }
  tray = null
}

const LOGIN_ITEM_NAME = 'JianxiaAIBeatSync'

function loginItemArgs() {
  return PACKAGED ? [] : [APP_DIR]
}

function loginItemOptions(enabled) {
  return {
    openAtLogin: Boolean(enabled),
    name: LOGIN_ITEM_NAME,
    path: process.execPath,
    args: loginItemArgs(),
  }
}

function loginItemEnabled() {
  // Windows getLoginItemSettings() has no name option. openAtLogin only checks
  // the default AppUserModelId value, so a custom Run name must be read from launchItems.
  const settings = app.getLoginItemSettings({ path: process.execPath, args: loginItemArgs() })
  const items = Array.isArray(settings.launchItems) ? settings.launchItems : []
  return items.some(item => String(item?.name || '') === LOGIN_ITEM_NAME && item.enabled !== false)
}

function applyLaunchWithWindows(enabled) {
  app.setLoginItemSettings(loginItemOptions(enabled))
  return loginItemEnabled()
}

function setLaunchWithWindows(enabled) {
  const applied = applyLaunchWithWindows(enabled)
  return desktopPrefs.writePrefs(DATA_DIR, { launchWithWindows: applied })
}

function syncLaunchWithWindows() {
  const prefs = desktopPrefs.readPrefs(DATA_DIR)
  applyLaunchWithWindows(prefs.launchWithWindows)
}

function uiLang() {
  return desktopPrefs.readPrefs(DATA_DIR).lang === 'en' ? 'en' : 'zh-CN'
}

function trayText(zh, en) {
  return uiLang() === 'en' ? en : zh
}

function applyTrayMenu() {
  if (!tray) return
  tray.setToolTip('剑侠AI卡点工具')
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: trayText('显示窗口', 'Show window'), click: () => showMainWindow() },
    { label: trayText('打开输出目录', 'Open output folder'), click: () => { fs.mkdirSync(OUTPUTS_DIR, { recursive: true }); shell.openPath(OUTPUTS_DIR) } },
    { type: 'separator' },
    { label: trayText('退出', 'Quit'), click: () => { quitting = true; app.quit() } },
  ]))
}

function createTray() {
  if (tray) return
  let image = nativeImage.createFromPath(ICON)
  if (image.isEmpty()) image = nativeImage.createEmpty()
  tray = new Tray(image.resize({ width: 16, height: 16 }))
  applyTrayMenu()
  tray.on('click', () => showMainWindow())
  tray.on('double-click', () => showMainWindow())
}

function desktopUrl() {
  if (DEV_URL) return DEV_URL
  let stamp = Date.now()
  try { stamp = Math.floor(fs.statSync(WEB_DIST_INDEX).mtimeMs) } catch { /* packaged/dev fallback */ }
  return `http://127.0.0.1:${enginePort}/?desktop_build=${stamp}`
}

async function loadDesktopWindow() {
  if (!mainWindow || mainWindow.isDestroyed()) return
  const url = desktopUrl()
  try { await mainWindow.webContents.session.clearCache() } catch { /* best effort */ }
  appendLog(`window loading ${url}`)
  await mainWindow.loadURL(url)
}

function watchWebBuild() {
  if (PACKAGED || DEV_URL || webBuildWatcher || !fs.existsSync(WEB_DIST_INDEX)) return
  webBuildWatcher = WEB_DIST_INDEX
  fs.watchFile(WEB_DIST_INDEX, { interval: 1200 }, (current, previous) => {
    if (current.mtimeMs === previous.mtimeMs) return
    clearTimeout(webReloadTimer)
    webReloadTimer = setTimeout(async () => {
      if (!mainWindow || mainWindow.isDestroyed() || quitting) return
      appendLog('web bundle rebuilt · refreshing embedded desktop window')
      try { await loadDesktopWindow() } catch (error) { appendLog(`desktop refresh failed: ${error}`) }
    }, 400)
  })
}

const gotLock = app.requestSingleInstanceLock()
if (!gotLock) {
  app.quit()
} else {
  app.on('second-instance', () => showMainWindow())
  app.whenReady().then(async () => {
    Menu.setApplicationMenu(null)
    registerIpc()
    try {
      preparePackagedRuntime()
      await startEngine()
      watchEngineHealth()
      await createWindow()
      createTray()
      syncLaunchWithWindows()
    } catch (error) {
      stopEngine()
      try {
        fs.mkdirSync(LOG_DIR, { recursive: true })
        fs.appendFileSync(path.join(LOG_DIR, 'desktop-engine.log'), `[${new Date().toISOString()}] startup failed: ${error?.stack || error}\n`)
      } catch { /* noop */ }
      dialog.showErrorBox(trayText('剑侠AI卡点工具 · 启动失败', '剑侠AI卡点工具 · Startup failed'), String(error?.message || error))
      app.quit()
    }
  }).catch(error => {
    dialog.showErrorBox(trayText('剑侠AI卡点工具 · 启动失败', '剑侠AI卡点工具 · Startup failed'), String(error?.stack || error))
    app.quit()
  })
  app.on('before-quit', () => {
    quitting = true
    clearTimeout(webReloadTimer)
    if (webBuildWatcher) { fs.unwatchFile(webBuildWatcher); webBuildWatcher = null }
    destroyTray()
    stopEngine()
  })
  app.on('window-all-closed', () => {
    if (process.platform === 'darwin') return
    if (!quitting && desktopPrefs.readPrefs(DATA_DIR).tray) return
    app.quit()
  })
}
