const { contextBridge, ipcRenderer, clipboard } = require('electron')

contextBridge.exposeInMainWorld('jxDesktop', {
  isDesktop: true,
  copyText: (text) => clipboard.writeText(String(text || '')),
  platform: process.platform,
  versions: {
    electron: process.versions.electron || '',
    chrome: process.versions.chrome || '',
    node: process.versions.node || '',
  },
  pickMediaFolder: () => ipcRenderer.invoke('jx:dialog:pick-folder'),
  openOutputs: () => ipcRenderer.invoke('jx:shell:open-outputs'),
  showItemInFolder: (relativeOutput) => ipcRenderer.invoke('jx:shell:show-output', relativeOutput),
  notify: (payload) => ipcRenderer.invoke('jx:notify', payload),
  minimize: () => ipcRenderer.send('jx:window:minimize'),
  toggleMaximize: () => ipcRenderer.send('jx:window:toggle-maximize'),
  closeWindow: () => ipcRenderer.send('jx:window:close'),
  getDesktopPrefs: () => ipcRenderer.invoke('jx:desktop:prefs'),
  setCloseToTray: (enabled) => ipcRenderer.invoke('jx:desktop:set-tray', Boolean(enabled)),
  setLaunchWithWindows: (enabled) => ipcRenderer.invoke('jx:desktop:set-autostart', Boolean(enabled)),
  setDesktopLang: (lang) => ipcRenderer.invoke('jx:desktop:set-lang', lang === 'en' ? 'en' : 'zh-CN'),
  openMiniPlayer: (payload) => ipcRenderer.invoke('jx:mini:open', payload),
  closeMiniPlayer: () => ipcRenderer.send('jx:mini:close'),
  toggleMiniTop: () => ipcRenderer.invoke('jx:mini:toggle-top'),
  onMiniClosed: (callback) => {
    const listener = () => callback()
    ipcRenderer.on('jx:mini:closed', listener)
    return () => ipcRenderer.removeListener('jx:mini:closed', listener)
  },
  onMaximizedChange: (callback) => {
    const listener = (_event, maximized) => callback(Boolean(maximized))
    ipcRenderer.on('jx:window:maximized', listener)
    return () => ipcRenderer.removeListener('jx:window:maximized', listener)
  },
  onEngineExited: (callback) => {
    const listener = (_event, payload) => callback(payload || {})
    ipcRenderer.on('jx:engine-exited', listener)
    return () => ipcRenderer.removeListener('jx:engine-exited', listener)
  },
})
