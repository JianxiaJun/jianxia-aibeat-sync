'use strict'

/**
 * Assemble a relocatable GPU runtime directory from the source checkout.
 * Source version stays 0.3.0; the staged engine and UI are stamped v1.00.
 */
const { spawnSync } = require('node:child_process')
const fs = require('node:fs')
const path = require('node:path')
const asar = require('@electron/asar')
const { sha256File } = require('../apps/desktop/brand-lock.cjs')

const ROOT = path.resolve(__dirname, '..')
const STAGE = process.env.JIANXIA_STAGE_DIR || path.join(ROOT, 'packaging', 'stage')
const PYTHON_HOME = process.env.JIANXIA_PYTHON_HOME || path.join(process.env.LOCALAPPDATA || '', 'Programs', 'Python', 'Python311')
const APP_EXE = '剑侠AI卡点工具.exe'

function log(message) {
  process.stdout.write(message + '\n')
}

function rm(target) {
  fs.rmSync(target, { recursive: true, force: true })
}

function mkdir(target) {
  fs.mkdirSync(target, { recursive: true })
}

function copyFile(from, to) {
  mkdir(path.dirname(to))
  fs.copyFileSync(from, to)
}

function robocopy(from, to, extraArgs = []) {
  mkdir(to)
  const result = spawnSync('robocopy', [from, to, '/E', '/NFL', '/NDL', '/NJH', '/NJS', '/NC', '/NS', '/NP', ...extraArgs], {
    windowsHide: true,
    encoding: 'utf8',
  })
  if ((result.status ?? 16) >= 8) {
    throw new Error(`robocopy failed ${from} -> ${to}: ${result.stdout || ''} ${result.stderr || ''}`)
  }
}

function copyTreeFiltered(from, to, skip) {
  mkdir(to)
  for (const entry of fs.readdirSync(from, { withFileTypes: true })) {
    const src = path.join(from, entry.name)
    const dst = path.join(to, entry.name)
    if (skip(src, entry)) continue
    if (entry.isDirectory()) copyTreeFiltered(src, dst, skip)
    else if (entry.isFile()) copyFile(src, dst)
  }
}

function findFfmpegBin() {
  if (process.env.JIANXIA_FFMPEG_BIN) return process.env.JIANXIA_FFMPEG_BIN
  const which = spawnSync('where.exe', ['ffmpeg'], { encoding: 'utf8' })
  const first = (which.stdout || '').split(/\r?\n/).map(s => s.trim()).find(Boolean)
  if (!first) throw new Error('找不到 ffmpeg，无法组装运行目录')
  return path.dirname(first)
}

function buildWeb() {
  log('building packaged web dist')
  const env = { ...process.env, VITE_JIANXIA_PACKAGED: '1' }
  const result = spawnSync('npm', ['run', 'build:web'], { cwd: ROOT, env, stdio: 'inherit', shell: true })
  if (result.status !== 0) throw new Error('前端构建失败')
}

function stageElectron() {
  log('staging Electron runtime')
  const dist = path.join(ROOT, 'node_modules', 'electron', 'dist')
  robocopy(dist, STAGE)
  const defaultApp = path.join(STAGE, 'resources', 'default_app.asar')
  if (fs.existsSync(defaultApp)) fs.unlinkSync(defaultApp)
  const renamed = path.join(STAGE, APP_EXE)
  const original = path.join(STAGE, 'electron.exe')
  if (fs.existsSync(renamed)) fs.unlinkSync(renamed)
  fs.renameSync(original, renamed)
}

async function stageAsar() {
  log('packing app.asar')
  const appDir = path.join(__dirname, 'app')
  rm(appDir)
  mkdir(path.join(appDir, 'assets'))
  for (const name of ['main.cjs', 'preload.cjs', 'brand-lock.cjs', 'desktop-prefs.cjs', 'brand-public.pem', 'brand-aes.txt']) {
    copyFile(path.join(ROOT, 'apps', 'desktop', name), path.join(appDir, name))
  }
  copyFile(path.join(ROOT, 'apps', 'desktop', 'assets', 'jianxia-mark.png'), path.join(appDir, 'assets', 'jianxia-mark.png'))
  fs.writeFileSync(path.join(appDir, 'package.json'), JSON.stringify({
    name: 'jianxia-aibeat-studio',
    productName: '剑侠AI卡点工具',
    version: '1.00',
    main: 'main.cjs',
  }, null, 2))
  mkdir(path.join(STAGE, 'resources'))
  await asar.createPackage(appDir, path.join(STAGE, 'resources', 'app.asar'))
}

function stageUi() {
  log('staging UI dist')
  const dest = path.join(STAGE, 'resources', 'ui')
  rm(dest)
  robocopy(path.join(ROOT, 'apps', 'web', 'dist'), dest)
}

function stageEngine() {
  log('staging engine and stamping v1.00')
  const dest = path.join(STAGE, 'resources', 'engine', 'jianxia')
  rm(path.join(STAGE, 'resources', 'engine'))
  copyTreeFiltered(path.join(ROOT, 'services', 'engine', 'jianxia'), dest, (src, entry) => {
    return entry.name === '__pycache__' || entry.name.endsWith('.pyc') || entry.name.endsWith('.pyo')
  })
  const initFile = path.join(dest, '__init__.py')
  const text = fs.readFileSync(initFile, 'utf8').replace('__version__ = "0.3.0"', '__version__ = "1.00"')
  if (!text.includes('__version__ = "1.00"')) throw new Error('未能在运行目录盖上 v1.00')
  fs.writeFileSync(initFile, text)
}

function stagePython() {
  log('staging relocatable Python 3.11')
  const dest = path.join(STAGE, 'resources', 'python')
  rm(dest)
  mkdir(dest)
  for (const name of ['python.exe', 'pythonw.exe', 'python3.dll', 'python311.dll', 'vcruntime140.dll', 'vcruntime140_1.dll', 'LICENSE.txt']) {
    const src = path.join(PYTHON_HOME, name)
    if (fs.existsSync(src)) copyFile(src, path.join(dest, name))
  }
  robocopy(path.join(PYTHON_HOME, 'DLLs'), path.join(dest, 'DLLs'))
  copyTreeFiltered(path.join(PYTHON_HOME, 'Lib'), path.join(dest, 'Lib'), (src, entry) => {
    const name = entry.name
    if (['site-packages', 'test', 'idlelib', 'tkinter', 'turtledemo', 'ensurepip', '__pycache__'].includes(name)) return true
    return name.endsWith('.pyc')
  })
  const site = path.join(dest, 'Lib', 'site-packages')
  robocopy(path.join(ROOT, '.venv', 'Lib', 'site-packages'), site, [
    '/XD', '__pycache__', 'pip', 'pytest', '_pytest', 'httpx', 'httpcore', 'pygments',
    '/XF', '*.pyc', '*.lib',
  ])
  const torchInclude = path.join(site, 'torch', 'include')
  if (fs.existsSync(torchInclude)) rm(torchInclude)
  const torchLib = path.join(site, 'torch', 'lib')
  if (fs.existsSync(torchLib)) {
    for (const name of fs.readdirSync(torchLib)) {
      if (name.toLowerCase().endsWith('.lib')) fs.unlinkSync(path.join(torchLib, name))
    }
  }
}

function stageFfmpeg() {
  log('staging FFmpeg')
  const bin = findFfmpegBin()
  const dest = path.join(STAGE, 'resources', 'ffmpeg')
  rm(dest)
  mkdir(dest)
  for (const name of fs.readdirSync(bin)) {
    if (name.toLowerCase() === 'ffplay.exe') continue
    const src = path.join(bin, name)
    if (fs.statSync(src).isFile()) copyFile(src, path.join(dest, name))
  }
  const licenseSrc = path.join(path.dirname(bin), 'LICENSE')
  const licenseDest = path.join(STAGE, 'resources', 'licenses')
  mkdir(licenseDest)
  if (fs.existsSync(licenseSrc)) copyFile(licenseSrc, path.join(licenseDest, 'FFMPEG-LICENSE.txt'))
  copyFile(path.join(ROOT, 'resources', 'licenses', 'THIRD_PARTY_NOTICES.md'), path.join(licenseDest, 'THIRD_PARTY_NOTICES.md'))
}

function stageResources() {
  log('staging models and LUTs')
  rm(path.join(STAGE, 'resources', 'models'))
  rm(path.join(STAGE, 'resources', 'luts'))
  robocopy(path.join(ROOT, 'resources', 'models'), path.join(STAGE, 'resources', 'models'))
  robocopy(path.join(ROOT, 'resources', 'luts'), path.join(STAGE, 'resources', 'luts'))
}

function writeRuntimeCatalog() {
  log('writing runtime.sha256')
  const pythonRoot = path.join(STAGE, 'resources', 'python')
  const lines = []
  const walk = (dir) => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name)
      if (entry.isDirectory()) {
        if (entry.name === '__pycache__') continue
        walk(full)
      } else if (entry.isFile()) {
        const rel = path.relative(STAGE, full).replace(/\\/g, '/')
        lines.push(`${sha256File(full)}  ${rel}`)
      }
    }
  }
  walk(pythonRoot)
  lines.sort((a, b) => a.slice(66).localeCompare(b.slice(66)))
  mkdir(path.join(STAGE, 'res'))
  fs.writeFileSync(path.join(STAGE, 'res', 'runtime.sha256'), lines.join('\n') + '\n')
}

function writeReadme() {
  const text = [
    '剑侠AI卡点工具 v1.00',
    '本地 AI 视频卡点、模板编排与镜头创作工具。',
    '素材、模板和成片保存在本目录的 data 文件夹。',
    '卸载程序默认保留 data。',
    '',
  ].join('\r\n')
  fs.writeFileSync(path.join(STAGE, '使用说明.txt'), text, 'utf8')
}

async function main() {
  if (!fs.existsSync(path.join(ROOT, 'apps', 'desktop', 'brand-public.pem'))) {
    throw new Error('缺少 apps/desktop/brand-public.pem，请先运行 packaging/generate-keys.cjs')
  }
  mkdir(STAGE)
  for (const name of fs.readdirSync(STAGE)) {
    if (name === 'data') continue
    rm(path.join(STAGE, name))
  }
  buildWeb()
  stageElectron()
  await stageAsar()
  stageUi()
  stageEngine()
  stagePython()
  stageFfmpeg()
  stageResources()
  writeRuntimeCatalog()
  writeReadme()
  log(`staged runtime at ${STAGE}`)
}

main().catch(error => {
  console.error(error)
  process.exit(1)
})
