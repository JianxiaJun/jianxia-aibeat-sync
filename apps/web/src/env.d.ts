/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_JIANXIA_PACKAGED?: string
}

declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<Record<string, unknown>, Record<string, unknown>, unknown>
  export default component
}

interface JxDesktopBridge {
  isDesktop: true
  platform: string
  versions: { electron: string; chrome: string; node: string }
    pickMediaFolder: () => Promise<string | null>
    copyText?: (text: string) => void
    openMiniPlayer?: (payload: { src: string; title: string; width?: number; height?: number }) => Promise<boolean>
    closeMiniPlayer?: () => void
    toggleMiniTop?: () => Promise<boolean>
    onMiniClosed?: (callback: () => void) => () => void
  openOutputs: () => Promise<{ ok: boolean; path?: string; error?: string }>
  showItemInFolder: (relativeOutput: string) => Promise<boolean>
  notify: (payload: { title: string; body: string }) => Promise<boolean>
  minimize: () => void
  toggleMaximize: () => void
  closeWindow: () => void
  getDesktopPrefs?: () => Promise<{ tray: boolean; launchWithWindows: boolean; lang?: 'zh-CN' | 'en' }>
  setCloseToTray?: (enabled: boolean) => Promise<{ tray: boolean; launchWithWindows: boolean; lang?: 'zh-CN' | 'en' }>
  setLaunchWithWindows?: (enabled: boolean) => Promise<{ tray: boolean; launchWithWindows: boolean; lang?: 'zh-CN' | 'en' }>
  setDesktopLang?: (lang: 'zh-CN' | 'en') => Promise<{ tray: boolean; launchWithWindows: boolean; lang?: 'zh-CN' | 'en' }>
  onMaximizedChange: (callback: (maximized: boolean) => void) => () => void
  onEngineExited?: (callback: (payload: { code?: number | null }) => void) => () => void
}

interface Window {
  jxDesktop?: JxDesktopBridge
}
