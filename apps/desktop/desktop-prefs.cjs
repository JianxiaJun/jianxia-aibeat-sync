'use strict'

/**
 * Desktop-shell preferences that the Electron main process must read
 * before the renderer is ready: close-to-tray and launch with Windows.
 */
const fs = require('node:fs')
const path = require('node:path')

const DEFAULTS = {
  tray: true,
  launchWithWindows: false,
  lang: 'zh-CN',
}

function prefsPath(dataDir) {
  return path.join(dataDir, 'desktop-prefs.json')
}

function normalize(raw) {
  const source = raw && typeof raw === 'object' ? raw : {}
  return {
    tray: typeof source.tray === 'boolean' ? source.tray : DEFAULTS.tray,
    launchWithWindows: typeof source.launchWithWindows === 'boolean' ? source.launchWithWindows : DEFAULTS.launchWithWindows,
    lang: source.lang === 'en' ? 'en' : DEFAULTS.lang,
  }
}

function readPrefs(dataDir) {
  try {
    return normalize(JSON.parse(fs.readFileSync(prefsPath(dataDir), 'utf8')))
  } catch {
    return { ...DEFAULTS }
  }
}

function writePrefs(dataDir, patch) {
  const next = normalize({ ...readPrefs(dataDir), ...(patch && typeof patch === 'object' ? patch : {}) })
  fs.mkdirSync(dataDir, { recursive: true })
  fs.writeFileSync(prefsPath(dataDir), JSON.stringify(next, null, 2))
  return next
}

module.exports = {
  DEFAULTS,
  readPrefs,
  writePrefs,
}
