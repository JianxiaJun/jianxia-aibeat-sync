'use strict'

/**
 * Packaged-app seal: verify RSA signature, then decrypt UI into updates/ui.
 * Development checkouts skip this lock and keep reading plaintext dist.
 */
const crypto = require('node:crypto')
const fs = require('node:fs')
const path = require('node:path')
// Electron treats *.asar as a virtual directory. Hashing the archive itself
// must use original-fs, while files packed inside app.asar still use patched fs.
let diskFs = fs
try {
  diskFs = require('original-fs')
} catch {
  diskFs = fs
}

const BRAND = '剑侠AI卡点工具'
const AUTHOR = '剑侠君'
const WEBSITE = 'https://jianxiaym.com'
const MAGIC = Buffer.from('JXENC1', 'ascii')
const UI_EXTS = new Set(['.html', '.js', '.css'])

function readClientMaterial(appDir) {
  const publicPem = fs.readFileSync(path.join(appDir, 'brand-public.pem'), 'utf8')
  const aesKey = Buffer.from(fs.readFileSync(path.join(appDir, 'brand-aes.txt'), 'utf8').trim(), 'base64')
  if (aesKey.length !== 32) throw new Error('界面密钥无效')
  return { publicPem, aesKey }
}

function isSealed(data) {
  return Buffer.isBuffer(data) && data.length >= MAGIC.length + 16 + 1 && data.subarray(0, MAGIC.length).equals(MAGIC)
}

function decrypt(data, aesKey) {
  const iv = data.subarray(MAGIC.length, MAGIC.length + 16)
  const cipher = data.subarray(MAGIC.length + 16)
  const decipher = crypto.createDecipheriv('aes-256-cbc', aesKey, iv)
  return Buffer.concat([decipher.update(cipher), decipher.final()])
}

function encrypt(plain, aesKey) {
  const iv = crypto.randomBytes(16)
  const cipher = crypto.createCipheriv('aes-256-cbc', aesKey, iv)
  const body = Buffer.concat([cipher.update(plain), cipher.final()])
  return Buffer.concat([MAGIC, iv, body])
}

function sha256(data) {
  return crypto.createHash('sha256').update(data).digest('hex')
}

function sha256File(file) {
  const hash = crypto.createHash('sha256')
  const fd = diskFs.openSync(file, 'r')
  const buf = Buffer.alloc(1024 * 1024)
  try {
    let bytes = 0
    while ((bytes = diskFs.readSync(fd, buf, 0, buf.length, null)) > 0) hash.update(buf.subarray(0, bytes))
  } catch (error) {
    error.message = `${error.message} · ${file}`
    throw error
  } finally {
    diskFs.closeSync(fd)
  }
  return hash.digest('hex')
}

function safeRelative(relative) {
  if (!relative || relative.includes('\\') || relative.startsWith('/') || relative.includes('..')) return false
  if (relative.length >= 2 && relative[1] === ':') return false
  return true
}

function canonical(table) {
  let text = `${BRAND}\n${AUTHOR}\n${WEBSITE}\n`
  for (const key of Object.keys(table).sort()) text += `${key}\n${table[key]}\n`
  return text
}

function isUiRelative(relative) {
  if (!relative.startsWith('resources/ui/')) return false
  return UI_EXTS.has(path.extname(relative).toLowerCase())
}

function walkFiles(root, relativeDir, visit) {
  const abs = path.join(root, relativeDir)
  if (!diskFs.existsSync(abs)) return
  for (const entry of diskFs.readdirSync(abs, { withFileTypes: true })) {
    const rel = `${relativeDir}/${entry.name}`.replace(/\\/g, '/')
    if (entry.isDirectory()) walkFiles(root, rel, visit)
    else if (entry.isFile()) visit(rel)
  }
}

function listProtected(root) {
  const files = []
  const add = (rel) => {
    if (!safeRelative(rel)) return
    if (diskFs.existsSync(path.join(root, rel)) && diskFs.statSync(path.join(root, rel)).isFile() && !files.includes(rel)) files.push(rel)
  }
  add('剑侠AI卡点工具.exe')
  add('resources/app.asar')
  add('resources/python/python.exe')
  add('resources/python/python311.dll')
  add('res/runtime.sha256')
  walkFiles(root, 'resources/ui', (rel) => {
    const ext = path.extname(rel).toLowerCase()
    if (UI_EXTS.has(ext) || ext === '.png' || ext === '.json') add(rel)
  })
  walkFiles(root, 'resources/engine/jianxia', (rel) => {
    if (rel.endsWith('.py')) add(rel)
  })
  walkFiles(root, 'resources/ffmpeg', (rel) => add(rel))
  walkFiles(root, 'resources/models', (rel) => add(rel))
  walkFiles(root, 'resources/luts', (rel) => add(rel))
  files.sort()
  return files
}

function readManifest(root) {
  const jsonPath = path.join(root, 'res', 'main.json')
  const sigPath = path.join(root, 'res', 'main.dat')
  if (!diskFs.existsSync(jsonPath) || !diskFs.existsSync(sigPath)) throw new Error('缺少品牌校验')
  const parsed = JSON.parse(diskFs.readFileSync(jsonPath, 'utf8'))
  if (parsed.brand !== BRAND || parsed.author !== AUTHOR || parsed.website !== WEBSITE) {
    throw new Error('品牌清单无法识别')
  }
  const files = parsed.files
  if (!files || typeof files !== 'object') throw new Error('品牌清单无法识别')
  const keys = Object.keys(files)
  if (!keys.length || keys.length > 500) throw new Error('品牌清单无法识别')
  const table = {}
  for (const key of keys) {
    const hash = String(files[key] || '').toLowerCase()
    if (!safeRelative(key) || hash.length !== 64) throw new Error('品牌清单路径无效')
    table[key] = hash
  }
  return { table, signature: Buffer.from(diskFs.readFileSync(sigPath, 'utf8').trim(), 'base64') }
}

function verifyRuntimeCatalog(root) {
  const catalogPath = path.join(root, 'res', 'runtime.sha256')
  if (!diskFs.existsSync(catalogPath)) throw new Error('缺少运行库校验')
  const lines = diskFs.readFileSync(catalogPath, 'utf8').split(/\r?\n/).filter(Boolean)
  for (const line of lines) {
    const split = line.indexOf('  ')
    if (split <= 0) throw new Error('运行库校验无法识别')
    const hash = line.slice(0, split).trim().toLowerCase()
    const rel = line.slice(split + 2).trim()
    if (!safeRelative(rel) || hash.length !== 64) throw new Error('运行库校验路径无效')
    const file = path.join(root, rel)
    if (!diskFs.existsSync(file)) throw new Error(`缺少文件 ${rel}`)
    const stat = diskFs.statSync(file)
    if (!stat.isFile()) throw new Error(`校验目标不是文件 ${rel}`)
    const size = stat.size
    const critical = rel === 'resources/python/python.exe' || rel === 'resources/python/python311.dll' || rel === 'resources/python/python3.dll'
    if (!critical && size > 32 * 1024 * 1024) continue
    if (sha256File(file) !== hash) throw new Error(`文件已被改动 ${rel}`)
  }
}

function verify(root, appDir) {
  const { publicPem, aesKey } = readClientMaterial(appDir)
  const { table, signature } = readManifest(root)
  const ok = crypto.verify('RSA-SHA256', Buffer.from(canonical(table), 'utf8'), publicPem, signature)
  if (!ok) throw new Error('品牌签名不匹配')
  for (const [rel, expected] of Object.entries(table)) {
    const file = path.join(root, rel)
    if (!diskFs.existsSync(file)) throw new Error(`缺少文件 ${rel}`)
    if (!diskFs.statSync(file).isFile()) throw new Error(`校验目标不是文件 ${rel}`)
    if (sha256File(file) !== expected) throw new Error(`文件已被改动 ${rel}`)
    if (!isUiRelative(rel)) continue
    const data = diskFs.readFileSync(file)
    if (!isSealed(data)) throw new Error(`界面文件未加密 ${rel}`)
    decrypt(data, aesKey)
  }
  verifyRuntimeCatalog(root)
}

function clearTree(target) {
  if (!diskFs.existsSync(target)) return
  diskFs.rmSync(target, { recursive: true, force: true })
}

function openUi(root, appDir) {
  const { aesKey } = readClientMaterial(appDir)
  const source = path.join(root, 'resources', 'ui')
  const dest = path.join(root, 'updates', 'ui')
  if (!diskFs.existsSync(source)) throw new Error('缺少界面目录')
  clearTree(dest)
  const mirror = (from, to) => {
    diskFs.mkdirSync(to, { recursive: true })
    for (const entry of diskFs.readdirSync(from, { withFileTypes: true })) {
      const src = path.join(from, entry.name)
      const dst = path.join(to, entry.name)
      if (entry.isDirectory()) mirror(src, dst)
      else if (UI_EXTS.has(path.extname(entry.name).toLowerCase())) {
        const data = diskFs.readFileSync(src)
        diskFs.writeFileSync(dst, isSealed(data) ? decrypt(data, aesKey) : data)
      } else {
        diskFs.copyFileSync(src, dst)
      }
    }
  }
  mirror(source, dest)
  return dest
}

function seal(root, privateKeyPath, appDir) {
  if (!privateKeyPath || !diskFs.existsSync(privateKeyPath)) throw new Error('找不到私钥')
  const rootFull = path.resolve(root) + path.sep
  const keyFull = path.resolve(privateKeyPath)
  if (keyFull.toLowerCase().startsWith(rootFull.toLowerCase())) throw new Error('私钥不能放在程序目录里')
  const { aesKey } = readClientMaterial(appDir)
  const privatePem = diskFs.readFileSync(privateKeyPath, 'utf8')
  const files = listProtected(root)
  if (!files.includes('剑侠AI卡点工具.exe')) throw new Error('程序目录里没有启动器')
  for (const rel of files) {
    if (!isUiRelative(rel)) continue
    const file = path.join(root, rel)
    const raw = diskFs.readFileSync(file)
    if (isSealed(raw)) continue
    const sealed = encrypt(raw, aesKey)
    const temp = file + '.sealing'
    diskFs.writeFileSync(temp, sealed)
    diskFs.copyFileSync(temp, file)
    diskFs.unlinkSync(temp)
  }
  const table = {}
  for (const rel of listProtected(root)) table[rel] = sha256File(path.join(root, rel))
  const signature = crypto.sign('RSA-SHA256', Buffer.from(canonical(table), 'utf8'), privatePem)
  const manifest = { brand: BRAND, author: AUTHOR, website: WEBSITE, files: table }
  diskFs.mkdirSync(path.join(root, 'res'), { recursive: true })
  diskFs.writeFileSync(path.join(root, 'res', 'main.json'), JSON.stringify(manifest))
  diskFs.writeFileSync(path.join(root, 'res', 'main.dat'), signature.toString('base64'))
  return Object.keys(table).length
}

module.exports = {
  BRAND,
  encrypt,
  decrypt,
  isSealed,
  listProtected,
  seal,
  verify,
  openUi,
  sha256,
  sha256File,
}
