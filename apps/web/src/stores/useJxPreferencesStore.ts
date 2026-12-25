import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { setRuntimeLang, type JxLang } from '@/i18n/applyLang'

export type JxTheme = 'dark' | 'light'
export type JxThemePreference = JxTheme | 'system'
export type JxUiScale = 1 | 1.1 | 1.2 | 1.3
export type { JxLang }

interface StoredPreferences {
  fps: number
  notifications: boolean
  autoOpenOutputs: boolean
  theme: JxThemePreference
  copyResult: boolean
  completionSound: boolean
  uiScale: JxUiScale
  lang: JxLang
}

const STORAGE_KEY = 'jianxia.preferences.v1'
const DEFAULTS: StoredPreferences = { fps: 30, notifications: true, autoOpenOutputs: false, theme: 'dark', copyResult: false, completionSound: true, uiScale: 1, lang: 'zh-CN' }
const ALLOWED_FPS = [24, 25, 30, 60]
const ALLOWED_UI_SCALE: JxUiScale[] = [1, 1.1, 1.2, 1.3]

function load(): StoredPreferences {
  try {
    const raw = JSON.parse(window.localStorage.getItem(STORAGE_KEY) || '{}') as Partial<StoredPreferences>
    return {
      fps: ALLOWED_FPS.includes(Number(raw.fps)) ? Number(raw.fps) : DEFAULTS.fps,
      notifications: typeof raw.notifications === 'boolean' ? raw.notifications : DEFAULTS.notifications,
      autoOpenOutputs: typeof raw.autoOpenOutputs === 'boolean' ? raw.autoOpenOutputs : DEFAULTS.autoOpenOutputs,
      theme: raw.theme === 'light' || raw.theme === 'system' ? raw.theme : 'dark',
      copyResult: typeof raw.copyResult === 'boolean' ? raw.copyResult : DEFAULTS.copyResult,
      completionSound: typeof raw.completionSound === 'boolean' ? raw.completionSound : DEFAULTS.completionSound,
      uiScale: ALLOWED_UI_SCALE.includes(Number(raw.uiScale) as JxUiScale) ? Number(raw.uiScale) as JxUiScale : DEFAULTS.uiScale,
      lang: raw.lang === 'en' ? 'en' : 'zh-CN',
    }
  } catch {
    return { ...DEFAULTS }
  }
}

export const useJxPreferencesStore = defineStore('jx-preferences', () => {
  const initial = load()
  const fps = ref(initial.fps)
  const notifications = ref(initial.notifications)
  const autoOpenOutputs = ref(initial.autoOpenOutputs)
  const themeMode = ref<JxThemePreference>(initial.theme)
  const systemDark = ref(typeof window !== 'undefined' ? window.matchMedia('(prefers-color-scheme: dark)').matches : true)
  window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener?.('change', (event: MediaQueryListEvent) => { systemDark.value = event.matches })
  const theme = computed<JxTheme>(() => themeMode.value === 'system' ? (systemDark.value ? 'dark' : 'light') : themeMode.value)
  const copyResult = ref(initial.copyResult)
  const completionSound = ref(initial.completionSound)
  const uiScale = ref<JxUiScale>(initial.uiScale)
  const lang = ref<JxLang>(initial.lang)

  function persist() {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify({ fps: fps.value, notifications: notifications.value, autoOpenOutputs: autoOpenOutputs.value, theme: themeMode.value, copyResult: copyResult.value, completionSound: completionSound.value, uiScale: uiScale.value, lang: lang.value }))
    } catch {
      // Private mode/storage limits: preferences still live for this session.
    }
  }
  function setFps(value: number) {
    if (!ALLOWED_FPS.includes(Number(value))) return
    fps.value = Number(value)
    persist()
  }
  function setNotifications(value: boolean) { notifications.value = Boolean(value); persist() }
  function setAutoOpenOutputs(value: boolean) { autoOpenOutputs.value = Boolean(value); persist() }
  function setCopyResult(value: boolean) { copyResult.value = Boolean(value); persist() }
  function setCompletionSound(value: boolean) { completionSound.value = Boolean(value); persist() }
  function setUiScale(value: number) { if (ALLOWED_UI_SCALE.includes(Number(value) as JxUiScale)) uiScale.value = Number(value) as JxUiScale; persist() }
  function setTheme(value: JxThemePreference) { themeMode.value = value === 'light' || value === 'system' ? value : 'dark'; persist() }
  function setLang(value: JxLang) {
    lang.value = value === 'en' ? 'en' : 'zh-CN'
    persist()
    setRuntimeLang(lang.value)
    void window.jxDesktop?.setDesktopLang?.(lang.value)
  }
  function reset() {
    fps.value = DEFAULTS.fps
    notifications.value = DEFAULTS.notifications
    autoOpenOutputs.value = DEFAULTS.autoOpenOutputs
    copyResult.value = DEFAULTS.copyResult
    completionSound.value = DEFAULTS.completionSound
    themeMode.value = DEFAULTS.theme
    uiScale.value = DEFAULTS.uiScale
    lang.value = DEFAULTS.lang
    persist()
    setRuntimeLang(lang.value)
    void window.jxDesktop?.setDesktopLang?.(lang.value)
  }
  return { fps, notifications, autoOpenOutputs, theme, themeMode, copyResult, completionSound, uiScale, lang, setFps, setNotifications, setAutoOpenOutputs, setCopyResult, setCompletionSound, setTheme, setUiScale, setLang, reset }
})
