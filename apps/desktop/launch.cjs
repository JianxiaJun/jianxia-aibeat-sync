/**
 * Tiny launcher that always starts Electron as a desktop process.
 * Some IDE/CI shells export ELECTRON_RUN_AS_NODE=1; inherited by the binary it would
 * silently run as plain Node and `require('electron').app` would be undefined.
 */
const { spawn } = require('node:child_process')
const electronBinary = require('electron')

const env = { ...process.env }
delete env.ELECTRON_RUN_AS_NODE
env.ELECTRON_ENABLE_LOGGING = process.env.ELECTRON_ENABLE_LOGGING || '0'

const child = spawn(electronBinary, ['.', ...process.argv.slice(2)], {
  cwd: __dirname,
  env,
  stdio: 'inherit',
  windowsHide: false,
})
child.on('error', error => { console.error('Unable to start Electron:', error); process.exit(1) })
child.on('exit', (code, signal) => {
  if (signal) process.kill(process.pid, signal)
  else process.exit(code ?? 0)
})
