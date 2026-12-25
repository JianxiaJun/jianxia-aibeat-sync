'use strict'

const path = require('node:path')
const brandLock = require('../apps/desktop/brand-lock.cjs')

const ROOT = path.resolve(__dirname, '..')
const STAGE = process.env.JIANXIA_STAGE_DIR || path.join(ROOT, 'packaging', 'stage')
const KEYS_DIR = process.env.JIANXIA_KEYS_DIR || path.join(ROOT, '..', 'jianxia-AIBeat-Sync-keys')
const privateKey = path.join(KEYS_DIR, 'brand.private.pem')
const appDir = path.join(__dirname, 'app')

const count = brandLock.seal(STAGE, privateKey, appDir)
brandLock.verify(STAGE, appDir)
process.stdout.write(`sealed ${count} protected files\n`)
