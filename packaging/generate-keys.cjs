'use strict'

/**
 * Generate Beat Sync brand keys. Private key stays outside the source tree
 * and outside any runtime/installer directory.
 */
const crypto = require('node:crypto')
const fs = require('node:fs')
const path = require('node:path')

const KEYS_DIR = process.env.JIANXIA_KEYS_DIR || path.resolve(__dirname, '..', '..', 'jianxia-AIBeat-Sync-keys')
const DESKTOP_DIR = path.resolve(__dirname, '..', 'apps', 'desktop')

function writeFile(file, data) {
  fs.mkdirSync(path.dirname(file), { recursive: true })
  fs.writeFileSync(file, data)
}

function main() {
  fs.mkdirSync(KEYS_DIR, { recursive: true })
  const privatePath = path.join(KEYS_DIR, 'brand.private.pem')
  const publicPath = path.join(KEYS_DIR, 'brand.public.pem')
  const aesPath = path.join(KEYS_DIR, 'brand.aes')
  if (fs.existsSync(privatePath) && fs.existsSync(publicPath) && fs.existsSync(aesPath)) {
    process.stdout.write(`keys already exist in ${KEYS_DIR}\n`)
  } else {
    const pair = crypto.generateKeyPairSync('rsa', { modulusLength: 2048 })
    writeFile(privatePath, pair.privateKey.export({ type: 'pkcs8', format: 'pem' }))
    writeFile(publicPath, pair.publicKey.export({ type: 'spki', format: 'pem' }))
    writeFile(aesPath, crypto.randomBytes(32).toString('base64') + '\n')
    process.stdout.write(`generated brand keys in ${KEYS_DIR}\n`)
  }
  fs.copyFileSync(publicPath, path.join(DESKTOP_DIR, 'brand-public.pem'))
  fs.copyFileSync(aesPath, path.join(DESKTOP_DIR, 'brand-aes.txt'))
  process.stdout.write('copied public key and AES material into apps/desktop for the packaged client\n')
}

main()
