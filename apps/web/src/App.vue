<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import markUrl from '@/assets/jianxia-mark.png'
import { JX_BEAT_PRESETS, useJxProjectStore } from '@/stores/useJxProjectStore'
import type { BeatPreset } from '@/api/jxClient'
import { jxToastState, showToast } from '@/composables/useJxToast'
import { useJxJobStore } from '@/stores/useJxJobStore'
import JxControlRail from '@/features/beat/JxControlRail.vue'
import JxPreviewStage from '@/features/beat/JxPreviewStage.vue'
import JxHistoryDrawer from '@/features/beat/JxHistoryDrawer.vue'
import JxVocalWorkspace from '@/features/beat/JxVocalWorkspace.vue'
import JxSceneWorkspace from '@/features/beat/JxSceneWorkspace.vue'
import JxAudioToolbox from '@/features/beat/JxAudioToolbox.vue'
import JxReframeWorkspace from '@/features/beat/JxReframeWorkspace.vue'
import JxTemplateWorkspace from '@/features/beat/JxTemplateWorkspace.vue'
import JxMyAssetsWorkspace from '@/features/beat/JxMyAssetsWorkspace.vue'
import JxLibraryDirsWorkspace from '@/features/beat/JxLibraryDirsWorkspace.vue'
import JxSettingsPanel from '@/features/beat/JxSettingsPanel.vue'
import JxOnboardingTour from '@/features/beat/JxOnboardingTour.vue'
import { readGuideProgress, type GuideId } from '@/onboarding/guides'
import { useJxPreferencesStore } from '@/stores/useJxPreferencesStore'
import type { JobView } from '@/api/jxClient'

const store = useJxProjectStore()
const jobStore = useJxJobStore()
const prefs = useJxPreferencesStore()
const { health } = storeToRefs(store)
const fallbackVersion = import.meta.env.VITE_JIANXIA_PACKAGED === '1' ? '1.00' : '0.3.0'
const appVersion = computed(() => health.value?.version || fallbackVersion)
watch(appVersion, (version) => {
  document.title = `剑侠AI卡点工具 · v${version}`
}, { immediate: true })
const theme = computed(() => prefs.theme)
type ModuleKey = 'beat' | 'scenes' | 'vocal' | 'tools' | 'reframe' | 'templates' | 'assets' | 'library' | 'history'
const activeModule = ref<ModuleKey>('beat')
const modules: { id: ModuleKey; label: string; icon: string }[] = [
  { id: 'beat', label: '卡点创作', icon: 'sparkles' },
  { id: 'scenes', label: '镜头分割', icon: 'film' },
  { id: 'vocal', label: '人声分离', icon: 'mic' },
  { id: 'tools', label: '音频工具箱', icon: 'sliders' },
  { id: 'reframe', label: '画幅重构', icon: 'crop' },
  { id: 'templates', label: '模板卡点', icon: 'stack' },
  { id: 'assets', label: '我的素材', icon: 'folder' },
  { id: 'library', label: '素材目录', icon: 'sliders' },
  { id: 'history', label: '历史记录', icon: 'clock' },
]
const settingsOpen = ref(false)
const onboardingRef = ref<InstanceType<typeof JxOnboardingTour>|null>(null); let onboardingRestore: {railHidden:boolean;navCollapsed:boolean}|null = null; const settingsTarget=ref(''); function openSettings(section=''){settingsTarget.value=section;settingsOpen.value=true}
const railHidden = ref(false)
const navCollapsed = ref(typeof window !== 'undefined' && window.localStorage.getItem('jianxia-module-menu-collapsed') === '1')
const PARAM_RAIL_KEY = 'jianxia.param-rail-width'; const PARAM_MIN = 330, PARAM_MAX = 720, PREVIEW_MIN = 620
const resizableModules = new Set<ModuleKey>(['beat','scenes','vocal','tools','reframe','templates'])
const readRailWidth = () => { const v=Number(window.localStorage.getItem(PARAM_RAIL_KEY)); return Number.isFinite(v)&&v>=PARAM_MIN&&v<=PARAM_MAX?v:PARAM_MIN }
const viewportWidth=ref(typeof window!=='undefined'?window.innerWidth:1600), paramRailDesired=ref(readRailWidth()), railResizing=ref(false)
const hasParamRail=computed(()=>resizableModules.has(activeModule.value))
const maxParamRailWidth=computed(()=>Math.max(PARAM_MIN,Math.min(PARAM_MAX,(viewportWidth.value-PREVIEW_MIN)/effectiveUiScale.value-(navCollapsed.value?58:190))))
const effectiveParamRailWidth=computed(()=>Math.max(PARAM_MIN,Math.min(maxParamRailWidth.value,paramRailDesired.value)))
const railResizeStyle=computed(()=>({ '--qx-panel-w': `${effectiveParamRailWidth.value}px` }))
const UI_SCALE_PRESETS=[1,1.1,1.2,1.3] as const, MIN_LAYOUT_WIDTH=1160
const requestedUiScale=computed(()=>prefs.uiScale)
const maxAllowedUiScale=computed(()=>{const fit=viewportWidth.value/MIN_LAYOUT_WIDTH;return [...UI_SCALE_PRESETS].reverse().find(v=>v<=fit+0.001)||1})
const effectiveUiScale=computed(()=>Math.min(requestedUiScale.value,maxAllowedUiScale.value))

let railResizeStart:{x:number;width:number}|null=null
function onViewportResize(){viewportWidth.value=window.innerWidth}
function saveRailWidth(value:number){paramRailDesired.value=Math.round(Math.max(PARAM_MIN,Math.min(maxParamRailWidth.value,value)));try{window.localStorage.setItem(PARAM_RAIL_KEY,String(paramRailDesired.value))}catch{/* preference optional */}}
function startRailResize(event:PointerEvent){if(!hasParamRail.value||event.button!==0)return;event.preventDefault();const handle=event.currentTarget as HTMLElement;handle.setPointerCapture?.(event.pointerId);railResizeStart={x:event.clientX,width:effectiveParamRailWidth.value};railResizing.value=true;window.addEventListener('pointermove',moveRailResize);window.addEventListener('pointerup',finishRailResize,{once:true});window.addEventListener('pointercancel',finishRailResize,{once:true})}
function moveRailResize(event:PointerEvent){if(!railResizeStart)return;paramRailDesired.value=Math.round(Math.max(PARAM_MIN,Math.min(maxParamRailWidth.value,railResizeStart.width+(event.clientX-railResizeStart.x)/effectiveUiScale.value)))}
function finishRailResize(){if(!railResizeStart)return;railResizeStart=null;railResizing.value=false;window.removeEventListener('pointermove',moveRailResize);window.removeEventListener('pointerup',finishRailResize);window.removeEventListener('pointercancel',finishRailResize);try{window.localStorage.setItem(PARAM_RAIL_KEY,String(paramRailDesired.value))}catch{/* preference optional */}}
function railResizeKey(event:KeyboardEvent){if(event.key==='ArrowRight'){event.preventDefault();saveRailWidth(effectiveParamRailWidth.value+16)}else if(event.key==='ArrowLeft'){event.preventDefault();saveRailWidth(effectiveParamRailWidth.value-16)}else if(event.key==='Home'){event.preventDefault();saveRailWidth(PARAM_MIN)}else if(event.key==='End'){event.preventDefault();saveRailWidth(maxParamRailWidth.value)}}

function toggleModuleMenu() {
  navCollapsed.value = !navCollapsed.value
  window.localStorage.setItem('jianxia-module-menu-collapsed', navCollapsed.value ? '1' : '0')
}
const presetOpen = ref(false)
const presetCard = ref<HTMLElement | null>(null)
const activePresetInfo = computed(() => store.activePresetInfo)
const isDesktop = typeof window !== 'undefined' && Boolean(window.jxDesktop?.isDesktop)
const engineExitMessage = ref('')
let offEngineExited: (() => void) | null = null
const maximized = ref(false)
let offMaximized: (() => void) | undefined

const presetTag = computed(() => ({ classic: '推荐', strong: '重拍', pulse: '硬切', soft: '两拍', custom: '手动' }[activePresetInfo.value.id]))
const presetHint = computed(() => ({
  classic: ['随音乐能量自然起伏', '，柔和转场保留呼吸感。'], strong: ['只保留高强度重拍', '，适合电子、DJ、摇滚。'], pulse: ['基本每拍一切', '，可切纯硬切或随机点缀等质感。'], soft: ['两拍一换', '，柔和溶解更适合抒情与慢摇。'], custom: ['当前为自定义方案', '，点选其他模式可恢复整套推荐值。'],
}[activePresetInfo.value.id]))
const estimatedCuts = computed(() => {
  if (store.rhythmMode === 'pulse') return store.previewCutCount
  return Math.min(store.previewCutCount, Math.max(0, (health.value?.limits.max_clips ?? 54) - 1))
})
async function choosePresetFromPicker(id: BeatPreset) {
  presetOpen.value = false
  await store.applyPreset(id)
}
async function startGuide(id: GuideId) {
  onboardingRestore = { railHidden: railHidden.value, navCollapsed: navCollapsed.value }
  settingsOpen.value = false; activeModule.value = id; railHidden.value = false; navCollapsed.value = false
  await nextTick(); await new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())))
  onboardingRef.value?.start(id)
}
function onOnboardingFinished() {
  if (onboardingRestore) { railHidden.value = onboardingRestore.railHidden; navCollapsed.value = onboardingRestore.navCollapsed; onboardingRestore = null }
}
function toggleRail() { railHidden.value = !railHidden.value }
async function onReframeNavigate(module: 'beat' | 'scenes', assetId: string) {
  store.offerReframeVideo(assetId)
  if (module === 'beat') {
    const adopted = await store.adoptReframeVideo(assetId)
    if (!adopted) { showToast('成片素材暂时无法载入，请刷新素材库后重试'); return }
  }
  activeModule.value = module
}
function onGlobalKey(event: KeyboardEvent) {
  if (!(event.ctrlKey || event.metaKey)) return
  if (event.key.toLowerCase() === 'b') { event.preventDefault(); toggleRail() }
  else if (event.key === ',') { event.preventDefault(); openSettings() }
  else if (event.key === 'Enter' && activeModule.value === 'beat') { event.preventDefault(); store.generate() }
}
function closePresetOutside(event: MouseEvent) { if (presetCard.value && !presetCard.value.contains(event.target as Node)) presetOpen.value = false }

function toggleTheme() {
  prefs.setTheme(theme.value === 'dark' ? 'light' : 'dark')
}

function onAssetsNavigate(module: 'beat'|'templates'|'reframe'|'scenes') { activeModule.value = module }
function openModule(module: ModuleKey) { activeModule.value = module; if (module === 'history') jobStore.loadHistory() }
function previewFromHistory(job: JobView) {
  if (store.restoreFromHistory(job)) {
    activeModule.value = 'beat'
    showToast('已从本地历史载入成片，右侧可直接播放', { success: true })
  }
}
function minimizeWindow() { window.jxDesktop?.minimize() }
function toggleMaximizeWindow() { window.jxDesktop?.toggleMaximize() }
function closeWindow() { window.jxDesktop?.closeWindow() }

onMounted(() => {
  document.documentElement.dataset.theme = theme.value
  store.initialize()
  jobStore.loadHistory()
  const autoTour = Boolean(window.jxDesktop?.isDesktop) || new URLSearchParams(window.location.search).get('tour_auto') === '1'
  if (autoTour && readGuideProgress().beat === undefined) setTimeout(() => { if (readGuideProgress().beat === undefined) startGuide('beat') }, 650)
  void window.jxDesktop?.setDesktopLang?.(prefs.lang)
  if (window.jxDesktop?.onMaximizedChange) offMaximized = window.jxDesktop.onMaximizedChange(value => { maximized.value = value })
  if (window.jxDesktop?.onEngineExited) offEngineExited = window.jxDesktop.onEngineExited(() => {
    engineExitMessage.value = '本地引擎已退出，当前窗口无法继续处理任务。请重新启动剑侠AI卡点工具。'
    showToast(engineExitMessage.value, { duration: 8000 })
  })
  window.addEventListener('resize',onViewportResize)
  document.addEventListener('keydown', onGlobalKey)
  document.addEventListener('click', closePresetOutside)
})
onBeforeUnmount(() => { offMaximized?.(); offEngineExited?.(); window.removeEventListener('resize',onViewportResize); window.removeEventListener('pointermove',moveRailResize); document.removeEventListener('keydown', onGlobalKey); document.removeEventListener('click', closePresetOutside) })
watch(theme, value => { document.documentElement.dataset.theme = value }, { immediate: true })
watch(effectiveUiScale, value => { document.documentElement.style.setProperty('zoom', String(value)); document.documentElement.style.setProperty('--jx-ui-scale', String(value)); document.documentElement.dataset.uiScale = String(value) }, { immediate: true })
</script>

<template>
  <svg class="jx-sprite" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
    <symbol id="i-sparkles" viewBox="0 0 24 24"><path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3z"/><path d="M19 14.5l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8.8-2.2z"/><path d="M5 16l.6 1.6L7.2 18l-1.6.6L5 20.2l-.6-1.6L2.8 18l1.6-.4L5 16z"/></symbol>
    <symbol id="i-image" viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="2.5"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 20.5"/></symbol>
    <symbol id="i-film" viewBox="0 0 24 24"><rect x="2.5" y="3" width="19" height="18" rx="2.5"/><path d="M7 3v18M17 3v18M2.5 12h19M2.5 7.5h4.5M2.5 16.5h4.5M17 7.5h4.5M17 16.5h4.5"/></symbol>
    <symbol id="i-mic" viewBox="0 0 24 24"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0M12 17v5M8 22h8"/></symbol>
    <symbol id="i-sliders" viewBox="0 0 24 24"><path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1.5 14h5M9.5 8h5M17.5 16h5"/></symbol>
    <symbol id="i-cpu" viewBox="0 0 24 24"><rect x="5" y="5" width="14" height="14" rx="2"/><rect x="9" y="9" width="6" height="6" rx=".8"/><path d="M9 1.5V5M15 1.5V5M9 19v3.5M15 19v3.5M1.5 9H5M1.5 15H5M19 9h3.5M19 15h3.5"/></symbol>
    <symbol id="i-moon" viewBox="0 0 24 24"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></symbol>
    <symbol id="i-sun" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></symbol>
    <symbol id="i-folder" viewBox="0 0 24 24"><path d="M3 7a2 2 0 0 1 2-2h4.2l2 2.2H19a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/></symbol>
    <symbol id="i-music" viewBox="0 0 24 24"><path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/></symbol>
    <symbol id="i-shuffle" viewBox="0 0 24 24"><path d="M16 3h5v5M4 20L21 3M21 16v5h-5M15 15l6 6M4 4l5 5"/></symbol>
    <symbol id="i-sort" viewBox="0 0 24 24"><path d="M4 6h10M4 12h7M4 18h4M17 5v14M14 16l3 3 3-3"/></symbol>
    <symbol id="i-chevdown" viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></symbol>
    <symbol id="i-check" viewBox="0 0 24 24"><path d="M20 6L9 17l-5-5"/></symbol>
    <symbol id="i-play" viewBox="0 0 24 24"><path d="M8 5.2v13.6a.8.8 0 0 0 1.2.7l11-6.8a.8.8 0 0 0 0-1.4l-11-6.8A.8.8 0 0 0 8 5.2z" fill="currentColor" stroke="none"/></symbol>
    <symbol id="i-pause" viewBox="0 0 24 24"><rect x="6" y="4.5" width="4.2" height="15" rx="1.2" fill="currentColor" stroke="none"/><rect x="13.8" y="4.5" width="4.2" height="15" rx="1.2" fill="currentColor" stroke="none"/></symbol>
    <symbol id="i-maximize" viewBox="0 0 24 24"><path d="M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3"/></symbol>
    <symbol id="i-exit-fullscreen" viewBox="0 0 24 24"><path d="M9 3v6H3M15 3v6h6M9 21v-6H3M15 21v-6h6"/></symbol>
    <symbol id="i-stack" viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1.8"/><rect x="14" y="3" width="7" height="7" rx="1.8"/><rect x="3" y="14" width="7" height="7" rx="1.8"/><rect x="14" y="14" width="7" height="7" rx="1.8"/></symbol>
    <symbol id="i-check-square" viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="4"/><path d="M7.5 12.2l3 3L16.8 9"/></symbol>
    <symbol id="i-trash" viewBox="0 0 24 24"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/></symbol>
    <symbol id="i-activity" viewBox="0 0 24 24"><path d="M22 12h-4l-3.2 8.5L8.4 3.5 5.2 12H2"/></symbol>
    <symbol id="i-zap" viewBox="0 0 24 24"><path d="M13 2L3.5 13.5H11L10 22l9.5-12H12l1-8z"/></symbol>
    <symbol id="i-lock" viewBox="0 0 24 24"><rect x="4" y="10.5" width="16" height="10.5" rx="2"/><path d="M8 10.5V7a4 4 0 0 1 8 0v3.5"/></symbol>
    <symbol id="i-arrow-right" viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6"/></symbol>
    <symbol id="i-arrow-left" viewBox="0 0 24 24"><path d="M19 12H5M11 6l-6 6 6 6"/></symbol>
    <symbol id="i-arrow-up" viewBox="0 0 24 24"><path d="M12 19V5M6 11l6-6 6 6"/></symbol>
    <symbol id="i-arrow-down" viewBox="0 0 24 24"><path d="M12 5v14M6 13l6 6 6-6"/></symbol>
    <symbol id="i-crop" viewBox="0 0 24 24"><path d="M6 3v15a2 2 0 0 0 2 2h13M3 6h13a2 2 0 0 1 2 2v13"/></symbol>
    <symbol id="i-circle-open" viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M12 3a9 9 0 1 1-8.6 6.3M3 4v5h5"/></symbol>
    <symbol id="i-circle-close" viewBox="0 0 24 24"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="2.5" fill="currentColor" stroke="none"/><path d="M12 4v3M12 17v3M4 12h3M17 12h3"/></symbol>
    <symbol id="i-radial" viewBox="0 0 24 24"><circle cx="12" cy="12" r="2"/><circle cx="12" cy="12" r="8"/><path d="M12 4v3M12 17v3M4 12h3M17 12h3M6.3 6.3l2.2 2.2M15.5 15.5l2.2 2.2M17.7 6.3l-2.2 2.2M8.5 15.5l-2.2 2.2"/></symbol>
    <symbol id="i-pixelize" viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1" opacity=".55"/><rect x="3" y="14" width="7" height="7" rx="1" opacity=".55"/><rect x="14" y="14" width="7" height="7" rx="1"/></symbol>
    <symbol id="i-flash" viewBox="0 0 24 24"><circle cx="12" cy="12" r="3.2"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M19.1 4.9L17 7M7 17l-2.1 2.1"/></symbol>
    <symbol id="i-fadeblack" viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M12 3.5a8.5 8.5 0 0 0 0 17z" fill="currentColor" stroke="none"/></symbol>
    <symbol id="i-distance" viewBox="0 0 24 24"><circle cx="12" cy="12" r="2.4"/><circle cx="12" cy="12" r="6" opacity=".65"/><circle cx="12" cy="12" r="9.5" opacity=".35"/></symbol>
    <symbol id="i-fadegrays" viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="3"/><path d="M7 9h10M7 12h10M7 15h10" opacity=".6"/><path d="M8 5v14M12 5v14M16 5v14" opacity=".28"/></symbol>
    <symbol id="i-zoom" viewBox="0 0 24 24"><path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/></symbol>
    <symbol id="i-blur" viewBox="0 0 24 24"><path d="M12 2.8l5.4 5.5a7.4 7.4 0 1 1-10.8 0L12 2.8z"/><path d="M8.4 14.2a3.8 3.8 0 0 0 3.6 3.2"/></symbol>
    <symbol id="i-fade" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor" stroke="none" opacity=".38"/></symbol>
    <symbol id="i-dissolve" viewBox="0 0 24 24"><circle cx="7" cy="7" r="2.2" fill="currentColor" stroke="none"/><circle cx="16" cy="8" r="1.5" fill="currentColor" stroke="none" opacity=".65"/><circle cx="10" cy="15" r="2" fill="currentColor" stroke="none" opacity=".8"/><circle cx="17.5" cy="16.5" r="1.4" fill="currentColor" stroke="none" opacity=".5"/><circle cx="5.5" cy="18" r="1" fill="currentColor" stroke="none" opacity=".5"/></symbol>
    <symbol id="i-loader" viewBox="0 0 24 24"><path d="M21 12a9 9 0 1 1-6.2-8.56"/></symbol>
    <symbol id="i-download" viewBox="0 0 24 24"><path d="M12 3v12M7 10l5 5 5-5M4 21h16"/></symbol>
    <symbol id="i-clock" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.2 2"/></symbol>
    <symbol id="i-x" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></symbol>
    <symbol id="i-minus" viewBox="0 0 24 24"><path d="M5 12h14"/></symbol>
    <symbol id="i-square" viewBox="0 0 24 24"><rect x="5" y="5" width="14" height="14" rx="1.6"/></symbol>
    <symbol id="i-copy" viewBox="0 0 24 24"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></symbol>
    <symbol id="i-info" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.2v.1"/></symbol>
    <symbol id="i-cut" viewBox="0 0 24 24"><circle cx="6" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><path d="M8.5 8.5L20 20M8.5 15.5L20 4"/></symbol>
    <symbol id="i-scissors" viewBox="0 0 24 24"><circle cx="6" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><path d="M8.5 8.5L20 20M8.5 15.5L20 4"/></symbol>
    <symbol id="i-upload" viewBox="0 0 24 24"><path d="M12 16V4M7 9l5-5 5 5M4 20h16"/></symbol>
    <symbol id="i-volume" viewBox="0 0 24 24"><path d="M4 9v6h4l5 4V5L8 9H4zM16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11"/></symbol>
    <symbol id="i-wand" viewBox="0 0 24 24"><path d="M4 20L16 8M14 4l1 3 3 1-3 1-1 3-1-3-3-1 3-1 1-3zM19 13l.6 1.8 1.9.7-1.9.7L19 18l-.6-1.8-1.9-.7 1.9-.7L19 13z"/></symbol>
    <symbol id="i-shield" viewBox="0 0 24 24"><path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3z"/><path d="M8.5 12l2.3 2.3 4.7-4.7"/></symbol>
    <symbol id="i-crop" viewBox="0 0 24 24"><path d="M6 2v16a2 2 0 0 0 2 2h14M2 6h16a2 2 0 0 1 2 2v14"/></symbol>
    <symbol id="i-eraser" viewBox="0 0 24 24"><path d="M4 15l9-9a2 2 0 0 1 3 0l4 4a2 2 0 0 1 0 3l-8 8H8l-4-4a2 2 0 0 1 0-3zM9.5 9.5l5 5M8 21h12"/></symbol>
    <symbol id="i-wave" viewBox="0 0 24 24"><path d="M2 12c2.5-7 4.5-7 7 0s4.5 7 7 0 4.5-7 6 0"/></symbol>
    <symbol id="i-clapper" viewBox="0 0 24 24"><path d="M3 10h18v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-9zM3 10l1.5-5 16 3-1 4M8 5.8l2.3 4.2M13.5 7l2.3 4"/></symbol>
  </svg>

  <div v-if="engineExitMessage" class="jx-engine-exit" role="alert">{{ engineExitMessage }}</div>
  <div class="jx-app ref-app" id="jxApp" :class="{ 'is-desktop': isDesktop, 'is-rail-hidden': railHidden, 'is-menu-collapsed': navCollapsed, 'is-rail-resizing': railResizing }" :style="railResizeStyle" data-brand="剑侠AI卡点工具" :data-version="`v${health?.version || fallbackVersion}`" :data-module="activeModule">
    <div class="jx-workspace" :class="{ 'is-module': activeModule !== 'beat' }">
      <!-- Shared 320px workbench rail: brand, modules, runtime, active feature controls -->
      <aside class="jx-rail ref035-rail" id="ref035Rail" aria-label="工作台侧边栏">
        <div class="jx-brand">
          <div class="jx-brand-mark"><img :src="markUrl" alt="剑侠AI品牌标识" /></div>
          <div class="jx-brand-text">
            <div class="jx-brand-line"><h1 class="jx-brand-title">剑侠AI卡点工具</h1><span class="jx-version">v{{ health?.version || fallbackVersion }}</span></div>
            <div class="jx-brand-sub">JIANXIA AI · BEAT STUDIO</div>
          </div>
          <button type="button" id="refRailToggle" class="jx-modern-rail-toggle" :class="{ 'is-menu-collapsed': navCollapsed }" :title="navCollapsed ? '展开功能菜单' : '收起功能菜单（只保留图标）'" :aria-label="navCollapsed ? '展开功能菜单' : '收起功能菜单'" :aria-expanded="!navCollapsed" @click="toggleModuleMenu"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M9 4v16M6 9l-1.5 1.5L6 12M6 9l1.5 1.5"/></svg></button>
        </div>
        <nav class="jx-topnav" :class="{ 'is-collapsed': navCollapsed }" aria-label="功能导航" data-tour="nav">
          <button v-for="m in modules" :key="m.id" type="button" class="jx-nav-item" :data-tour="m.id" :class="{ 'is-active': activeModule === m.id }" :aria-current="activeModule === m.id ? 'page' : undefined" :title="navCollapsed ? m.label : undefined" :aria-label="m.label" @click="openModule(m.id)"><svg class="jx-ic"><use :href="`#i-${m.icon}`" /></svg><span class="jx-nav-label">{{ m.label }}</span><em v-if="m.id==='history' && jobStore.activeQueue.length" class="jx-nav-queue-badge" :title="`${jobStore.queuedCount} 个排队，${jobStore.runningCount} 个运行中`">{{ jobStore.activeQueue.length>9?'9+':jobStore.activeQueue.length }}</em></button>
        </nav>
        <template v-if="activeModule === 'beat'">
          <section class="ref-card ref-type-card" aria-label="画面类型" data-tour="media-mode">
            <h3>画面类型 <span class="right">选择素材类型</span></h3>
            <div class="jx-mode-switch" role="group" aria-label="素材模式">
              <button type="button" class="jx-mode-btn" data-mode="image" :class="{ 'is-active': store.mode === 'image' }" :aria-pressed="store.mode === 'image'" :disabled="store.rendering" @click="store.setMode('image')"><svg class="jx-ic"><use href="#i-image" /></svg>图片卡点</button>
              <button type="button" class="jx-mode-btn" data-mode="video" :class="{ 'is-active': store.mode === 'video' }" :aria-pressed="store.mode === 'video'" :disabled="store.rendering" @click="store.setMode('video')"><svg class="jx-ic"><use href="#i-film" /></svg>视频卡点</button>
              <button type="button" class="jx-mode-btn" data-mode="mixed" :class="{ 'is-active': store.mode === 'mixed' }" :aria-pressed="store.mode === 'mixed'" :disabled="store.rendering" title="图片与视频按文件名或随机顺序混合编排到同一条卡点时间线" @click="store.setMode('mixed')"><svg class="jx-ic"><use href="#i-stack" /></svg>混合卡点</button>
            </div>
          </section>
          <section ref="presetCard" class="ref-card ref-mode-card" aria-label="卡点模式" data-guide="beat-rhythm">
            <h3>卡点模式 <span class="right">5 档预设</span></h3>
            <button type="button" class="ref-mode-pick" id="refModePick" aria-haspopup="listbox" :aria-expanded="presetOpen" :disabled="store.rendering || store.analysisLoading || store.loading || store.audioUploading" @click.stop="presetOpen = !presetOpen">
              <span class="ref-mode-icon"><svg class="jx-ic"><use :href="`#i-${activePresetInfo.icon}`" /></svg></span><span class="ref-mode-name">{{ activePresetInfo.label }}</span><span class="ref-mode-tag" :class="{ 'is-orange': activePresetInfo.id === 'pulse' || activePresetInfo.id === 'strong' }">{{ presetTag }}</span><span class="ref-mode-meta">{{ estimatedCuts }} 切点</span><svg class="jx-ic chev"><use href="#i-chevdown" /></svg>
            </button>
            <div v-show="presetOpen" class="ref-mode-menu" id="refModeMenu" role="listbox">
              <button v-for="p in JX_BEAT_PRESETS" :key="p.id" type="button" role="option" class="ref-mode-option" :class="{ 'is-active': store.activePreset === p.id }" :data-ref-mode="p.id" :aria-selected="store.activePreset === p.id" @click="choosePresetFromPicker(p.id)"><span class="oi">{{ p.label }}<em>{{ p.id === 'pulse' ? 'PULSE CUT' : p.id === 'soft' ? 'SOFT GLOW' : p.id === 'strong' ? 'ACCENT' : p.id === 'custom' ? 'MANUAL' : 'CLASSIC' }}</em></span><small>{{ p.desc }}</small><svg class="jx-ic om"><use href="#i-check" /></svg></button>
            </div>
            <div class="ref-mode-hint"><b id="refModeHint">{{ presetHint[0] }}</b><span>{{ presetHint[1] }}</span></div>
          </section>
          <JxControlRail />
        </template>
        <div v-else id="v35ModuleRail" class="v35-module-rail"></div>
        <footer class="ref-global-footer" aria-label="全局工具" data-tour="footer">
          <div class="ref-foot-icons">
            <button type="button" id="jxSettingsBtn" class="jx-icon-btn ref-settings-gear" title="设置（Ctrl+,）" aria-label="偏好设置" @click="openSettings()"><span class="ref-gear-glyph" aria-hidden="true">⚙</span></button>
            <button type="button" id="jxThemeToggle" class="jx-icon-btn" :title="theme === 'dark' ? '切换至浅色主题' : '切换至深色主题'" aria-label="切换明暗主题" @click="toggleTheme"><svg class="jx-ic jx-theme-moon"><use href="#i-moon" /></svg><svg class="jx-ic jx-theme-sun"><use href="#i-sun" /></svg></button>
            <button type="button" id="jxHelpBtn" class="jx-about-chip jx-help-chip" title="新手引导与帮助" aria-label="打开新手引导" @click="openSettings('help')">帮助</button>
            <button type="button" class="jx-about-chip" title="关于" @click="openSettings('about')">关于</button>
          </div>
        </footer>
        <div v-if="hasParamRail" class="jx-param-resize-handle" :class="{ 'is-dragging': railResizing }" role="separator" aria-orientation="vertical" aria-label="调整参数栏宽度，拖动右边缘" :aria-valuemin="PARAM_MIN" :aria-valuemax="maxParamRailWidth" :aria-valuenow="effectiveParamRailWidth" :title="`拖动调整参数栏宽度（${effectiveParamRailWidth}px）· 双击恢复默认`" tabindex="0" @pointerdown="startRailResize" @dblclick="saveRailWidth(PARAM_MIN)" @keydown="railResizeKey"></div>
      </aside>

      <JxPreviewStage v-if="activeModule === 'beat'" :theme="theme" />
      <JxSceneWorkspace v-else-if="activeModule === 'scenes'" />
      <JxVocalWorkspace v-else-if="activeModule === 'vocal'" />
      <JxAudioToolbox v-else-if="activeModule === 'tools'" />
      <JxReframeWorkspace v-else-if="activeModule === 'reframe'" @navigate="onReframeNavigate" />
      <JxTemplateWorkspace v-else-if="activeModule === 'templates'" />
      <JxMyAssetsWorkspace v-else-if="activeModule === 'assets'" @navigate="onAssetsNavigate" />
      <JxLibraryDirsWorkspace v-else-if="activeModule === 'library'" />
      <JxHistoryDrawer v-else :open="true" embedded @preview="previewFromHistory" />
    </div>

    <button v-if="railHidden" type="button" id="refRailRestore" class="ref-rail-restore" title="展开侧边栏（Ctrl+B）" aria-label="展开侧边栏" @click="toggleRail">
      <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M9 4v16M15 9l1.5 1.5L15 12M15 9l-1.5 1.5"/></svg>
    </button>

    <div v-if="isDesktop" class="v35-window-dock" aria-label="窗口控制">
      <button type="button" class="jx-window-btn" title="最小化" aria-label="最小化" @click="minimizeWindow"><svg class="jx-ic"><use href="#i-minus" /></svg></button>
      <button type="button" class="jx-window-btn" title="最大化 / 还原" aria-label="最大化或还原" @click="toggleMaximizeWindow"><svg class="jx-ic"><use :href="maximized ? '#i-copy' : '#i-square'" /></svg></button>
      <button type="button" class="jx-window-btn is-close" title="关闭" aria-label="关闭窗口" @click="closeWindow"><svg class="jx-ic"><use href="#i-x" /></svg></button>
    </div>
  </div>
  <JxSettingsPanel :open="settingsOpen" :initial-section="settingsTarget" :current-module="activeModule" :effective-ui-scale="effectiveUiScale" @guide="(id) => { settingsOpen = false; startGuide(id) }" @close="settingsOpen = false" />
  <JxOnboardingTour ref="onboardingRef" @finished="onOnboardingFinished" />

  <div id="jxToast" class="jx-toast" :class="{ 'is-show': jxToastState.visible, 'is-success': jxToastState.success }" role="status" aria-live="polite">
    <span class="jx-toast-icon"><svg class="jx-ic"><use :href="jxToastState.success ? '#i-check' : '#i-sparkles'" /></svg></span>
    <span>{{ jxToastState.text }}</span>
  </div>
</template>
