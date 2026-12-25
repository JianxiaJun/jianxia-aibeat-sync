<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import {
  JX_ASPECTS, JX_BEAT_PRESETS, JX_CORE_TRANSITION_IDS, JX_LIGHT_DIRECTIONS, JX_LIGHT_FX, JX_LUTS, JX_PULSE_TEXTURES, JX_TRANSITION_CATEGORIES, JX_TRANSITIONS, useJxProjectStore,
} from '@/stores/useJxProjectStore'
import { useJxJobStore } from '@/stores/useJxJobStore'
import { showToast } from '@/composables/useJxToast'
import { useJxLibrary } from '@/composables/useJxLibrary'
import { jxApi, type TransitionName } from '@/api/jxClient'

const store = useJxProjectStore()
const jobStore = useJxJobStore()
const library = useJxLibrary()
const {
  audio, analysis, analysisLoading, analysisError, audioUploading, mediaUploading,
  mode, aspect, sort, transition, transitionDuration, lut, detect, threshold, beatOffset, fps,
  activeMedia, activeLut, aspectInfo, rendering, sourceTitle, sourceMeta, activePreset, rhythmMode, pulseStep, pulseTexture,
  previewCutCount, activePulseTexture, fxMode, fxIntensity, fxDirection,
} = storeToRefs(store)

const activeLightFx = computed(() => JX_LIGHT_FX.find(item => item.id === fxMode.value) || JX_LIGHT_FX[0])
const fxDirectionRelevant = computed(() => fxMode.value === 'sweep' || fxMode.value === 'full')
function onFxIntensity(event: Event) {
  store.setFxIntensity(Number((event.target as HTMLInputElement).value))
}

const audioInput = ref<HTMLInputElement | null>(null)
const audioDirInput = ref<HTMLInputElement | null>(null)
const mediaInput = ref<HTMLInputElement | null>(null)
const mediaDirInput = ref<HTMLInputElement | null>(null)
const dirBrowserOpen = ref(false); const dirBrowserTarget = ref<'media'|'audio'>('media'); const dirBrowserData = ref<any>(null); const dirBrowserLoading = ref(false)
const lutOpen = ref(false)
const lutWrap = ref<HTMLElement | null>(null)
const selectedAudioId = ref(store.audio?.id || '')
const auditionAudio = ref<HTMLAudioElement | null>(null)
const auditionPlaying = ref(false)
const auditionUrl = computed(() => store.audio?.id ? `/api/v1/assets/${encodeURIComponent(store.audio.id)}/audio?v=${store.audio.size || 0}` : '')
const availableAudio = computed(() => library.audio.value.filter(a => a.source !== 'demo' && a.id !== 'demo_luori_track'))
const audioListed = computed(() => availableAudio.value.some(a => a.id === selectedAudioId.value))
const audioChooseBusy = computed(() => rendering.value || audioUploading.value || analysisLoading.value || store.loading)

const aspectOptions = [
  { id: 'portrait' as const, title: '竖屏 9:16', glyph: 'is-portrait' },
  { id: 'landscape' as const, title: '横屏 16:9', glyph: 'is-landscape' },
  { id: 'square' as const, title: '方形 1:1', glyph: 'is-square' },
]

const assetLoading = computed(() => store.loading || audioUploading.value || analysisLoading.value || mediaUploading.value)
const busy = computed(() => rendering.value || assetLoading.value)
const generateLabel = computed(() => {
  if (rendering.value) return `正在合成 · ${Math.round(jobStore.progress)}%`
  if (store.loading) return '正在启动本地引擎…'
  if (audioUploading.value) return '正在导入音乐…'
  if (analysisLoading.value) return 'AI 正在分析节拍…'
  if (mediaUploading.value) return '正在导入素材…'
  return '生成并加入队列'
})

const durationText = computed(() => {
  const total = analysis.value?.duration ?? audio.value?.duration ?? 0
  if (!total) return '--:--'
  const s = Math.floor(total)
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
})
const audioTitle = computed(() => {
  if (!audio.value) return store.loading ? '正在读取音乐…' : '尚未选择音乐'
  return audio.value.filename.replace(/\.[^.]+$/, '')
})
const audioMeta = computed(() => {
  if (store.loading) return '连接本地引擎中…'
  if (audioUploading.value) return '正在上传音乐文件…'
  if (analysisLoading.value) return 'Beat This · 正在提取节拍与能量…'
  if (!audio.value) return '支持 MP3 / WAV / M4A / FLAC'
  if (analysis.value) {
    return `${Math.round(analysis.value.bpm)} BPM · ${analysis.value.beat_count} 个拍点 · ${durationText.value}`
  }
  if (analysisError.value) return '节拍分析失败，点击音乐卡片重试'
  return `${durationText.value} · 等待分析`
})
const audioStatus = computed(() => {
  if (audioUploading.value) return { label: '上传中', cls: 'is-working' }
  if (analysisLoading.value) return { label: '分析中', cls: 'is-working' }
  if (analysis.value) return { label: '已分析', cls: '' }
  if (analysisError.value) return { label: '待重试', cls: 'is-error' }
  return { label: '待分析', cls: 'is-idle' }
})
const rangeStyle = computed(() => ({ '--jx-range-p': `${((transitionDuration.value - 0.03) / (0.25 - 0.03)) * 100}%` }))
const offsetStyle = computed(() => ({ '--jx-range-p': `${((beatOffset.value + 0.5) / 1) * 100}%` }))
const offsetLabel = computed(() => `${beatOffset.value > 0 ? '+' : ''}${beatOffset.value.toFixed(2)} s`)
const estimatedCuts = computed(() => {
  if (rhythmMode.value === 'pulse') return previewCutCount.value
  const budget = Math.max(0, (store.health?.limits.max_clips ?? 54) - 1)
  return Math.min(previewCutCount.value, budget)
})
const presetSummary = computed(() => {
  if (store.loading) return '连接本地引擎…'
  if (audioUploading.value) return '等待音乐上传…'
  if (analysisLoading.value) return '正在聆听音乐 · 自动分析节拍…'
  if (!analysis.value) return analysisError.value ? '分析未完成 · 可重新选择音乐' : '选择音乐后自动分析'
  if (rhythmMode.value === 'pulse') {
    const texture = pulseStep.value === 2 ? '柔和溶解'
      : pulseTexture.value === 'hard' ? '纯硬切'
        : pulseTexture.value === 'accent' ? '随机点缀约25%'
          : pulseTexture.value === 'light' ? '随机轻转场约50%'
            : pulseTexture.value === 'full' ? '全随机转场100%'
              : `固定${JX_TRANSITIONS.find(t => t.id === transition.value)?.label ?? '转场'}`
    return `预计 ${estimatedCuts.value} 个卡点 · ${estimatedCuts.value + 1} 个镜头 · ${pulseStep.value === 1 ? '每拍一切' : '两拍一换'} · ${texture}`
  }
  return `预计 ${estimatedCuts.value} 个卡点 · ${estimatedCuts.value + 1} 个镜头 · 强度阈值 ${threshold.value.toFixed(2)}`
})
function choosePreset(id: typeof activePreset.value) {
  store.applyPreset(id)
}
const pulseControls = computed(() => rhythmMode.value === 'pulse' && pulseStep.value === 1)
const pulseDurationOptions = [
  { value: 0.05, label: '轻', desc: '0.05s' }, { value: 0.07, label: '标准', desc: '0.07s' }, { value: 0.09, label: '明显', desc: '0.09s' },
]
const coreTransitions = JX_TRANSITIONS.filter(t => JX_CORE_TRANSITION_IDS.includes(t.id))
const fixedEffects = computed(() => coreTransitions.filter(t => t.id !== 'none' && t.id !== 'random'))
const transMoreOpen = ref(false)
const extendedPicker = ref<HTMLElement | null>(null)
async function toggleExtendedPicker() {
  transMoreOpen.value = !transMoreOpen.value
  if (transMoreOpen.value) {
    await nextTick()
    extendedPicker.value?.scrollIntoView({ block: 'start', behavior: 'smooth' })
  }
}
const extendedGroups = computed(() => JX_TRANSITION_CATEGORIES.map(group => ({ ...group, items: JX_TRANSITIONS.filter(t => group.ids.includes(t.id)) })))
const extendedSelected = computed(() => !JX_CORE_TRANSITION_IDS.includes(transition.value))
const extendedSelectedLabel = computed(() => extendedSelected.value ? JX_TRANSITIONS.find(t => t.id === transition.value)?.label || '已选' : '更多')
watch(pulseTexture, () => { transMoreOpen.value = false })
function chooseCoreTransition(id: TransitionName) {
  transMoreOpen.value = false
  store.setTransition(id)
}
function chooseFixedTransition(id: TransitionName) {
  transMoreOpen.value = false
  store.setPulseFixedEffect(id as Exclude<TransitionName, 'none' | 'random'>)
}
function chooseExtendedTransition(id: TransitionName) {
  if (pulseControls.value && pulseTexture.value === 'fixed') chooseFixedTransition(id)
  else chooseCoreTransition(id)
  transMoreOpen.value = false
}
const pulseIs = (id: typeof pulseTexture.value) => pulseTexture.value === id

function openAudioPicker() {
  if (!rendering.value && !audioUploading.value) audioInput.value?.click()
}
async function onAudioPicked(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (file) {
    await store.selectAudio(file)
    try { await library.refresh() } catch { /* upload toast already reported the real error */ }
  }
}
const AUDIO_FILE_RE = /\.(mp3|wav|m4a|flac|ogg|aac|opus|wma)$/i
const dirBrowseKind = computed<'image'|'video'|'audio'|'mixed'>(() => dirBrowserTarget.value === 'audio' ? 'audio' : mode.value === 'image' ? 'image' : mode.value === 'video' ? 'video' : 'mixed')
async function browseLocalDirectory(path: string | null = null) {
  dirBrowserLoading.value = true
  try { dirBrowserData.value = await jxApi.browseDirectory(path, dirBrowseKind.value) }
  catch (exc) { showToast(exc instanceof Error ? exc.message : String(exc), { duration: 4500 }) }
  finally { dirBrowserLoading.value = false }
}
async function openDirectoryBrowser(target: 'media' | 'audio') {
  if (rendering.value || mediaUploading.value || audioUploading.value || analysisLoading.value) return
  dirBrowserTarget.value = target; dirBrowserData.value = null; dirBrowserOpen.value = true
  await browseLocalDirectory()
}
function enterLocalDirectory(dir: { name: string; path: string }) { browseLocalDirectory(dir.path) }
function closeDirectoryBrowser() { if (!dirBrowserLoading.value) dirBrowserOpen.value = false }
function dirSize(bytes: number) { return bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB` }
async function confirmLocalDirectory() {
  const data = dirBrowserData.value; if (!data?.path || dirBrowserLoading.value) return
  const target = dirBrowserTarget.value; const path = data.path; dirBrowserOpen.value = false
  if (target === 'audio') {
    try {
      const result = await jxApi.scanAudioDirectory(path); const a = result.items[0]
      if (!a) { showToast('该文件夹顶层没有支持的音频文件'); return }
      await store.selectAudioAsset({ ...a, kind: 'audio' })
      if (result.count > 1) showToast(`目录中找到 ${result.count} 首音乐，已载入第 1 首：${a.filename}`, { duration: 3600 })
    } catch (exc) { showToast(exc instanceof Error ? exc.message : String(exc), { duration: 5000 }) }
  } else { await store.scanMediaFolder(path) }
}
function openAudioDirPicker() { openDirectoryBrowser('audio') }
async function onAudioDirPicked(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  const audioFiles = files
    .filter(file => file.type.startsWith('audio/') || AUDIO_FILE_RE.test(file.name))
    .sort((a, b) => a.name.localeCompare(b.name, 'zh-CN', { numeric: true, sensitivity: 'base' }))
  if (!audioFiles.length) {
    showToast('所选目录里没有找到支持的音频文件（MP3 / WAV / M4A / FLAC / OGG / AAC）', { duration: 4500 })
    return
  }
  if (rendering.value || audioUploading.value) return
  if (audioFiles.length > 1) showToast(`目录中找到 ${audioFiles.length} 首音乐，已载入第 1 首：${audioFiles[0].name}`, { duration: 3600 })
  await store.selectAudio(audioFiles[0], false)
  try { await library.refresh() } catch { /* upload toast already reported the real error */ }
}
async function onLibraryAudioChange() {
  const asset = availableAudio.value.find(a => a.id === selectedAudioId.value)
  if (!asset) return
  stopAudition()
  await store.selectAudioAsset({ id: asset.id, kind: 'audio', filename: asset.filename, size: asset.size, duration: asset.duration })
}
function stopAudition() {
  const el = auditionAudio.value
  if (el && !el.paused) el.pause()
  auditionPlaying.value = false
}
async function toggleAudition() {
  const el = auditionAudio.value
  if (!el || !store.audio || audioChooseBusy.value) return
  if (!el.paused) { el.pause(); return }
  try {
    await el.play()
  } catch {
    auditionPlaying.value = false
    showToast('当前音乐试听加载失败，请确认音频文件可用或重新上传')
  }
}
watch(() => store.audio?.id, id => { selectedAudioId.value = id || '' })
watch(() => store.audio?.id, () => { stopAudition() })
function openMediaPicker() {
  if (!rendering.value && !mediaUploading.value) mediaInput.value?.click()
}
async function openDirPicker() { await openDirectoryBrowser('media') }
async function onMediaPicked(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  if (files.length) await store.addMediaFiles(files)
}
async function onMediaDirPicked(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  if (files.length) await store.addMediaFiles(files, false)
}
function onRangeInput(event: Event) {
  store.setTransitionDuration(Number((event.target as HTMLInputElement).value))
}
function onOffsetInput(event: Event) {
  store.setBeatOffset(Number((event.target as HTMLInputElement).value))
}
const lutNotes: Record<string, string> = {
  none: '保留素材原本色彩与曝光，不做额外调色',
  cinema: '青绿阴影配琥珀高光，电影感强，适合人物与叙事',
  warm: '金色高光与温暖阴影，适合黄昏、回忆与慢节奏',
  neon: '紫红高饱和、霓虹夜景感，适合电子、DJ、舞蹈',
  forest: '清透绿色与柔和亮部，适合森林、旅行、夏日',
  ice: '冷青蓝高光与深海军蓝阴影，适合电子、科技、夜景',
  blackgold: '深黑压暗、琥珀金高光与强对比，适合舞台、说唱与力量感重拍',
  sakura: '淡粉高光、柔和对比与微抬阴影，适合人像、甜美舞蹈',
  sunset: '橙红高光渐变紫红阴影，适合海边、旅行与日落',
  midnight: '冷蓝低饱和、压暗高光与深蓝阴影，适合雨夜、情绪与慢摇',
  lime: '明亮黄绿、清新通透，适合户外、森林与运动',
  vintage: '抬高黑位、低饱和微泛黄，复古胶片与街拍感',
  mono: '高对比银盐黑白，干净层次，适合强节奏与纪实',
  random: '逐镜头随机混合全部 13 种固定调色，按任务 seed 可复现',
}
function lutDescription(id: string) {
  const item = JX_LUTS.find(entry => entry.id === id)
  return `${item?.name || id} · ${item?.en || ''} — ${lutNotes[id] || ''}`
}
function pickLut(id: typeof lut.value) {
  store.setLut(id)
  lutOpen.value = false
}
function closeLutOnOutside(event: MouseEvent) {
  if (lutWrap.value && !lutWrap.value.contains(event.target as Node)) lutOpen.value = false
}
function onKey(event: KeyboardEvent) {
  if (event.key === 'Escape') lutOpen.value = false
}
async function openOutputs() {
  if (window.jxDesktop?.openOutputs) {
    const opened = await window.jxDesktop.openOutputs()
    if (opened.ok) showToast('已在资源管理器中打开成片输出目录', { success: true })
    else showToast(opened.error || '成片保存在项目 data/outputs 目录')
    return
  }
  try {
    const res = await fetch('/api/v1/system/open-outputs', { method: 'POST' })
    if (!res.ok) throw new Error('open failed')
    showToast('已在资源管理器中打开成片输出目录', { success: true })
  } catch {
    showToast('成片保存在项目 data/outputs 目录；桌面打包版将直接打开文件夹')
  }
}

onMounted(() => {
  document.addEventListener('click', closeLutOnOutside)
  document.addEventListener('keydown', onKey)
  library.refresh().catch(() => { /* library is an enhancement; upload still works */ })
})
onBeforeUnmount(() => {
  document.removeEventListener('click', closeLutOnOutside)
  document.removeEventListener('keydown', onKey)
  stopAudition()
})
</script>

<template>
  <div class="v35-beat-controls" :class="{ 'is-locked': rendering }" aria-label="创作参数">
    <input ref="audioInput" type="file" accept=".mp3,.wav,.m4a,.flac,.ogg,.aac,audio/*" hidden @change="onAudioPicked" />
    <input ref="audioDirInput" type="file" webkitdirectory multiple hidden @change="onAudioDirPicked" />
    <input ref="mediaInput" type="file" multiple :accept="mode === 'image' ? '.jpg,.jpeg,.png,.webp,.bmp,image/*' : mode === 'video' ? '.mp4,.mov,.mkv,.webm,.avi,.m4v,.flv,.wmv,video/*' : '.jpg,.jpeg,.png,.webp,.bmp,.mp4,.mov,.mkv,.webm,.avi,.m4v,.flv,.wmv,image/*,video/*'" hidden @change="onMediaPicked" />
  <input ref="mediaDirInput" type="file" webkitdirectory multiple hidden @change="onMediaDirPicked" />

    <div class="jx-rail-scroll">
      <!-- 01 卡点模式：一键节奏预设 -->
      <section class="jx-group jx-preset-section" aria-labelledby="jxLabelPreset">
        <div class="jx-group-head">
          <h2 class="jx-label" id="jxLabelPreset"><span class="jx-step">01</span>卡点模式</h2>
          <span class="jx-hint">点选即自动分析 · 重排切点</span>
        </div>
        <div class="jx-preset-grid" role="group" aria-label="卡点模式预设">
          <button v-for="p in JX_BEAT_PRESETS" :key="p.id" type="button" class="jx-preset-card" :class="[`is-${p.accent}`, { 'is-active': activePreset === p.id }]" :data-preset="p.id" :aria-pressed="activePreset === p.id" :disabled="rendering || analysisLoading || store.loading || audioUploading" :title="p.desc" @click="choosePreset(p.id)">
            <span class="jx-preset-icon"><svg class="jx-ic"><use :href="`#i-${p.icon}`" /></svg></span>
            <span class="jx-preset-copy"><span class="jx-preset-title"><b>{{ p.label }}</b><em>{{ p.tag }}</em></span><small>{{ p.desc }}</small></span>
            <span class="jx-preset-check"><svg class="jx-ic"><use href="#i-check" /></svg></span>
          </button>
        </div>
        <div class="jx-preset-summary" :class="{ 'is-busy': analysisLoading }" aria-live="polite"><span class="jx-live-dot" :class="{ 'is-warn': !analysis }"></span><span>{{ presetSummary }}</span></div>
      </section>

      <!-- 02 画面规格 -->
      <section class="jx-group" aria-labelledby="jxLabelAspect" data-guide="beat-aspect">
        <div class="jx-group-head">
          <h2 class="jx-label" id="jxLabelAspect"><span class="jx-step">03</span>画面规格</h2>
          <span class="jx-hint">30 FPS · 自动居中裁切</span>
        </div>
        <div class="jx-aspect-grid" role="group" aria-label="输出画幅">
          <button v-for="item in aspectOptions" :key="item.id" type="button" class="jx-aspect-btn" :data-aspect="item.id" :class="{ 'is-active': aspect === item.id }" :aria-pressed="aspect === item.id" :disabled="rendering" @click="store.setAspect(item.id)">
            <span class="jx-aspect-glyph" :class="item.glyph"></span>
            <span class="jx-aspect-text"><span class="jx-aspect-name">{{ item.title }}</span><span class="jx-aspect-res">{{ JX_ASPECTS[item.id].res }}</span></span>
          </button>
        </div>
      </section>

      <!-- 04 素材来源 -->
      <section class="jx-group" aria-labelledby="jxLabelSource" data-guide="beat-source">
        <div class="jx-group-head">
          <h2 class="jx-label" id="jxLabelSource"><span class="jx-step">04</span>素材来源</h2>
          <div class="jx-mini-seg" role="group" aria-label="素材排序">
            <button type="button" :class="{ 'is-active': sort === 'random' }" :aria-pressed="sort === 'random'" :disabled="rendering" @click="store.setSort('random')"><svg class="jx-ic"><use href="#i-shuffle" /></svg>随机</button>
            <button type="button" :class="{ 'is-active': sort === 'name' }" :aria-pressed="sort === 'name'" :disabled="rendering" @click="store.setSort('name')"><svg class="jx-ic"><use href="#i-sort" /></svg>文件名</button>
          </div>
        </div>
        <div class="jx-source-card" :class="{ 'is-empty': !activeMedia.length }">
          <div class="jx-source-icon"><svg class="jx-ic"><use href="#i-folder" /></svg></div>
          <div class="jx-source-info">
            <div class="jx-source-path" :title="sourceTitle">{{ sourceTitle }}</div>
            <div class="jx-source-meta"><span class="jx-live-dot"></span><b>{{ sourceMeta }}</b></div>
          </div>
          <div class="jx-source-actions">
            <button type="button" class="jx-ghost-btn" :disabled="rendering || mediaUploading" title="选择一个或多个图片 / 视频文件" @click="openMediaPicker">选文件</button>
            <button type="button" class="jx-ghost-btn" :disabled="rendering || mediaUploading" title="读取整个素材文件夹" @click="openDirPicker">选目录</button>
          </div>
        </div>
        </section>

      <!-- 04 转场与调色 -->
      <section class="jx-group" aria-labelledby="jxLabelStyle" data-guide="beat-style">
        <div class="jx-group-head">
          <h2 class="jx-label" id="jxLabelStyle"><span class="jx-step">05</span>转场与调色</h2>
          <span class="jx-hint">让画面跟着鼓点呼吸</span>
        </div>
        <div v-if="pulseControls" class="jx-pulse-texture">
          <div class="jx-texture-options" role="group" aria-label="极速脉冲切换质感">
            <button v-for="tex in JX_PULSE_TEXTURES" :key="tex.id" type="button" class="jx-texture-btn" :class="{ 'is-active': pulseTexture === tex.id }" :data-texture="tex.id" :aria-pressed="pulseTexture === tex.id" :title="tex.desc" :disabled="rendering" @click="store.setPulseTexture(tex.id)">
              <svg class="jx-ic"><use :href="`#i-${tex.icon}`" /></svg><span><b>{{ tex.label }}</b><small>{{ tex.tag }}</small></span>
            </button>
          </div>
          <p class="jx-texture-desc"><svg class="jx-ic"><use href="#i-info" /></svg><span>{{ activePulseTexture.desc }}</span></p>
          <div v-if="pulseTexture === 'fixed'" class="jx-fixed-effects" role="group" aria-label="固定转场效果">
            <button v-for="item in fixedEffects" :key="item.id" type="button" class="jx-chip" :class="{ 'is-active': transition === item.id }" :aria-pressed="transition === item.id" :title="item.title" :disabled="rendering" @click="chooseFixedTransition(item.id)">{{ item.label }}</button>
            <button type="button" class="jx-chip jx-trans-more-chip" :class="{ 'is-active': extendedSelected, 'is-open': transMoreOpen }" :aria-expanded="transMoreOpen" aria-controls="jxExtendedTransitions" :title="transMoreOpen ? '收起扩展转场' : '展开更多：16种新增转场特效'" :disabled="rendering" @click="toggleExtendedPicker"><svg class="jx-ic"><use href="#i-sparkles" /></svg>{{ extendedSelectedLabel }}<svg class="jx-ic jx-chip-chev"><use href="#i-chevdown" /></svg></button>
          </div>
          <div v-if="pulseTexture !== 'hard'" class="jx-pulse-duration" role="group" aria-label="脉冲转场时长">
            <span>转场时长</span>
            <button v-for="d in pulseDurationOptions" :key="d.value" type="button" class="jx-chip" :class="{ 'is-active': Math.abs(transitionDuration - d.value) < 0.005 }" :aria-pressed="Math.abs(transitionDuration - d.value) < 0.005" :disabled="rendering" :title="`${d.label} ${d.desc}`" @click="store.setPulseTransitionDuration(d.value)">{{ d.label }} <small>{{ d.desc }}</small></button>
          </div>
        </div>
        <template v-else>
          <div class="jx-transitions" role="group" aria-label="转场效果" data-guide="beat-transition">
            <button v-for="item in coreTransitions" :key="item.id" type="button" class="jx-trans-btn" :class="{ 'is-active': transition === item.id }" :aria-pressed="transition === item.id" :title="item.title" :disabled="rendering" @click="chooseCoreTransition(item.id)">
              <svg class="jx-ic"><use :href="`#i-${item.icon}`" /></svg><span>{{ item.label }}</span>
            </button>
            <button type="button" class="jx-trans-btn jx-trans-more-tile" :class="{ 'is-active': extendedSelected, 'is-open': transMoreOpen }" :aria-expanded="transMoreOpen" aria-controls="jxExtendedTransitions" :title="transMoreOpen ? '收起扩展转场' : '展开更多：16种新增转场特效，全部进入随机转场池'" :disabled="rendering" @click="toggleExtendedPicker"><svg class="jx-ic"><use href="#i-sparkles" /></svg><span>{{ extendedSelectedLabel }}</span></button>
          </div>
          <div class="jx-slider-row">
            <label class="jx-slider-label" for="jxTransDur">转场时长</label>
            <input id="jxTransDur" class="jx-range" type="range" min="0.03" max="0.25" step="0.01" :value="transitionDuration" :style="rangeStyle" :disabled="rendering || transition === 'none'" aria-label="转场时长，单位秒" @input="onRangeInput" />
            <output class="jx-range-val" for="jxTransDur">{{ transition === 'none' ? '硬切' : `${transitionDuration.toFixed(2)} s` }}</output>
          </div>
        </template>
        <div v-if="(!pulseControls) || pulseTexture === 'fixed'" v-show="transMoreOpen" id="jxExtendedTransitions" ref="extendedPicker" class="jx-trans-more-panel" role="group" aria-label="扩展转场特效">
            <div class="jx-trans-more-head"><b>扩展转场 <small>16 种</small></b><button type="button" aria-label="收起扩展转场" @click="transMoreOpen = false">收起 <svg class="jx-ic"><use href="#i-arrow-up" /></svg></button></div>
            <div v-for="group in extendedGroups" :key="group.id" class="jx-trans-more-group">
              <h4>{{ group.label }} <small>{{ group.items.length }} 种</small></h4>
              <div class="jx-trans-more-items">
                <button v-for="item in group.items" :key="item.id" type="button" :class="{ 'is-active': transition === item.id }" :aria-pressed="transition === item.id" :title="item.title" :disabled="rendering" @click="chooseExtendedTransition(item.id)"><svg class="jx-ic"><use :href="`#i-${item.icon}`" /></svg><span>{{ item.label }}</span></button>
              </div>
            </div>
            <p class="jx-trans-more-note"><svg class="jx-ic"><use href="#i-info" /></svg><span>新增 16 种原生转场，也会进入「随机」与极速脉冲的随机转场池；悬停可看说明。</span></p>
        </div>
        <div ref="lutWrap" class="jx-lut" data-guide="beat-lut">
          <button type="button" class="jx-lut-btn" aria-haspopup="listbox" :aria-expanded="lutOpen" aria-controls="jxLutMenu" :disabled="rendering" @click.stop="lutOpen = !lutOpen">
            <span class="jx-lut-swatch" :style="{ background: activeLut.swatch }"></span>
            <span class="jx-lut-name">{{ activeLut.name }} · {{ activeLut.en }}</span>
            <span class="jx-lut-tag">3D LUT</span>
            <svg class="jx-ic jx-chev"><use href="#i-chevdown" /></svg>
          </button>
          <div v-show="lutOpen" id="jxLutMenu" class="jx-lut-menu" role="listbox" aria-label="LUT 调色预设">
            <div class="jx-lut-menu-head"><b>色彩风格</b><small>13 种固定调色 · 随机可混合</small></div>
            <button v-for="item in JX_LUTS" :key="item.id" type="button" class="jx-lut-item" :class="{ 'is-active': lut === item.id }" role="option" :aria-selected="lut === item.id" :title="lutDescription(item.id)" @click="pickLut(item.id)">
              <span class="jx-lut-swatch" :style="{ background: item.swatch }"></span>
              <span class="jx-lut-item-name">{{ item.name }}</span>
              <span class="jx-lut-item-code">{{ item.en }}</span>
              <svg class="jx-ic jx-check"><use href="#i-check" /></svg>
            </button>
          </div>
        </div>
        <div class="jx-light-fx" :class="{ 'is-on': fxMode !== 'off' }" data-guide="beat-fx">
          <div class="jx-fx-head"><b><svg class="jx-ic"><use href="#i-sparkles" /></svg>动态光效</b><span>真实烧录进成片</span></div>
          <div class="jx-fx-modes" role="group" aria-label="成片动态光效">
            <button v-for="item in JX_LIGHT_FX" :key="item.id" type="button" :data-fx="item.id" :class="{ 'is-active': fxMode === item.id }" :aria-pressed="fxMode === item.id" :title="item.desc" :disabled="rendering" @click="store.setFxMode(item.id)">
              <svg class="jx-ic"><use :href="`#i-${item.icon}`" /></svg><span><b>{{ item.label }}</b><small>{{ item.tag }}</small></span>
            </button>
          </div>
          <p class="jx-fx-desc"><svg class="jx-ic"><use href="#i-info" /></svg><span>{{ activeLightFx.desc }}</span></p>
          <div v-if="fxMode !== 'off'" class="jx-fx-tuning">
            <div class="jx-fx-row">
              <label for="jxFxIntensity">光效强度</label>
              <input id="jxFxIntensity" class="jx-range" type="range" min="0" max="100" step="5" :value="fxIntensity" :style="rangeStyle" :disabled="rendering" aria-label="成片动态光效强度" @input="onFxIntensity" />
              <output for="jxFxIntensity">{{ fxIntensity }}%</output>
            </div>
            <div class="jx-fx-dir" :class="{ 'is-muted': !fxDirectionRelevant }">
              <span>扫光方向</span>
              <div role="group" aria-label="扫光方向">
                <button v-for="dir in JX_LIGHT_DIRECTIONS" :key="dir.id" type="button" :class="{ 'is-active': fxDirection === dir.id }" :aria-pressed="fxDirection === dir.id" :title="dir.label" :disabled="rendering || !fxDirectionRelevant" @click="store.setFxDirection(dir.id)">{{ dir.arrow }}{{ dir.short }}</button>
              </div>
            </div>
          </div>
          <p v-else class="jx-fx-offnote"><svg class="jx-ic"><use href="#i-lock" /></svg><span>关闭时沿用原始渲染速度与色彩，不增加编码阶段</span></p>
        </div>
      </section>

      <!-- 06 音乐与节拍 -->
      <section class="jx-group" aria-labelledby="jxLabelMusic" data-guide="beat-music">
        <div class="jx-group-head">
          <h2 class="jx-label" id="jxLabelMusic"><span class="jx-step">06</span>音乐与节拍</h2>
          <div class="jx-mini-seg" role="group" aria-label="节拍检测模式">
            <button type="button" :class="{ 'is-active': detect === 'beat' }" :aria-pressed="detect === 'beat'" :disabled="rendering || analysisLoading" @click="store.setDetect('beat')">智能节拍</button>
            <button type="button" :class="{ 'is-active': detect === 'strong' }" :aria-pressed="detect === 'strong'" :disabled="rendering || analysisLoading" @click="store.setDetect('strong')">强鼓点</button>
          </div>
        </div>
        <div class="jx-audio-card jx-audio-card-selectable" data-tour="music" :class="{ 'is-auditioning': auditionPlaying }">
          <div class="jx-cover"><svg class="jx-ic"><use href="#i-music" /></svg></div>
          <div class="jx-track-info">
            <div class="jx-audio-select-wrap">
              <select v-model="selectedAudioId" class="jx-audio-select" :disabled="audioChooseBusy" aria-label="下拉选择已上传的音乐" title="下拉选择音乐" @change="onLibraryAudioChange">
                <option v-if="!selectedAudioId" value="" disabled>{{ availableAudio.length ? '请选择已上传音乐' : '暂无已上传音乐，请点下方按钮导入' }}</option>
                <option v-if="selectedAudioId && !audioListed" :value="selectedAudioId">{{ audioTitle }}</option>
                <option v-for="a in availableAudio" :key="a.id" :value="a.id">{{ a.filename }}</option>
              </select>
              <svg class="jx-ic jx-audio-select-chev" aria-hidden="true"><use href="#i-chevdown" /></svg>
            </div>
            <div class="jx-track-meta">{{ audioMeta }}</div>
          </div>
          <div class="jx-track-side">
            <button type="button" class="jx-audition-btn" :class="{ 'is-playing': auditionPlaying }" :disabled="!audio || audioUploading || store.loading" :title="auditionPlaying ? '暂停试听当前音乐' : '试听当前音乐'" :aria-label="auditionPlaying ? '暂停试听' : '试听当前音乐'" @click.stop="toggleAudition">
              <svg class="jx-ic"><use :href="auditionPlaying ? '#i-pause' : '#i-play'" /></svg><span>{{ auditionPlaying ? '暂停' : '试听' }}</span>
            </button>
            <span class="jx-analyzed" :class="audioStatus.cls">
              <svg v-if="audioStatus.cls === 'is-working'" class="jx-ic jx-spin-ic"><use href="#i-loader" /></svg>
              <svg v-else-if="audioStatus.cls === ''" class="jx-ic"><use href="#i-check" /></svg>
              {{ audioStatus.label }}
            </span>
          </div>
        </div>
        <div class="jx-audio-actions">
          <button type="button" class="jx-audio-action is-primary" :disabled="audioChooseBusy" title="从电脑选择一首 MP3 / WAV / M4A / FLAC / OGG / AAC" @click="openAudioPicker"><svg class="jx-ic"><use href="#i-upload" /></svg><span>{{ audioUploading ? '上传中…' : '上传音乐' }}</span></button>
          <button type="button" class="jx-audio-action" :disabled="audioChooseBusy" title="选择音乐文件夹，自动载入其中第一首支持的音频" @click="openAudioDirPicker"><svg class="jx-ic"><use href="#i-folder" /></svg><span>选目录</span></button>
        </div>
        <audio ref="auditionAudio" class="jx-audition-audio" :src="auditionUrl" preload="metadata" hidden @play="auditionPlaying = true" @pause="auditionPlaying = false" @ended="auditionPlaying = false"></audio>
        <div class="jx-offset-row" data-guide="beat-offset">
          <label for="jxBeatOffset">节拍偏移</label>
          <input id="jxBeatOffset" class="jx-range" type="range" min="-0.5" max="0.5" step="0.01" :value="beatOffset" :style="offsetStyle" :disabled="rendering || analysisLoading || !analysis" aria-label="节拍切点偏移，正值向后，负值向前" @input="onOffsetInput">
          <output for="jxBeatOffset" title="正值向后移动切点，负值向前移动">{{ offsetLabel }}</output>
          <button type="button" class="jx-offset-reset" title="重置为 0.00 s" :disabled="rendering || analysisLoading || !analysis || beatOffset === 0" @click="store.setBeatOffset(0)">↺</button>
        </div>
      </section>
    </div>

    <footer class="jx-rail-footer">
      <div class="jx-summary-row">
        <span class="jx-summary-left"><span class="jx-live-dot"></span><b>{{ aspectInfo.ratio }} · {{ aspectInfo.footer }} · {{ fps }} FPS</b><span class="jx-summary-dot">·</span><span>{{ mode === 'image' ? '图片卡点' : mode === 'mixed' ? '混合卡点' : '视频卡点' }}</span></span>
        <span class="jx-summary-eta">时长 <b>{{ durationText }}</b></span>
      </div>
      <div class="jx-card-batch-row"><span>同配置生成</span><div role="group" aria-label="同配置生成份数"><button v-for="n in ([1,2,3,5] as const)" :key="n" type="button" :class="{ 'is-active': store.batchCount === n }" :disabled="rendering" @click="store.batchCount = n">{{ n }}份</button></div><small>{{ store.batchCount > 1 ? `每份独立随机种子 · 共${store.batchCount}个任务` : '单份直接入队' }}</small></div>
      <div class="jx-generate-row">
        <button type="button" id="jxGenerateBtn" data-tour="generate" class="jx-generate-btn" :class="{ 'is-busy': busy }" :disabled="busy" @click="store.generate()">
          <span class="jx-spinner" aria-hidden="true"></span>
          <svg class="jx-ic jx-gen-icon"><use href="#i-sparkles" /></svg>
          <span>{{ generateLabel }}</span>
          <svg class="jx-ic jx-gen-arrow"><use href="#i-arrow-right" /></svg>
        </button>
        <button type="button" class="jx-dir-btn" title="打开输出目录" aria-label="打开输出目录" @click="openOutputs"><svg class="jx-ic"><use href="#i-folder" /></svg></button>
      </div>
      <div class="ref-secondary-row">
        <button type="button" :disabled="rendering || mediaUploading" title="选择一个或多个图片 / 视频文件" @click="openMediaPicker"><svg class="jx-ic"><use href="#i-shuffle" /></svg>选择素材</button>
        <button type="button" title="打开成片输出目录" @click="openOutputs"><svg class="jx-ic"><use href="#i-folder" /></svg>打开输出目录</button>
      </div>
      <div class="jx-local-note"><svg class="jx-ic"><use href="#i-lock" /></svg>本地 AI 处理 · 素材与音乐只留在你的电脑</div>
    </footer>
  </div>

<Teleport to="body">
  <Transition name="jx-drawer">
    <div v-if="dirBrowserOpen" class="jx-dirbrowser-backdrop" @click.self="closeDirectoryBrowser">
      <section class="jx-dirbrowser" role="dialog" aria-modal="true" aria-label="选择素材文件夹">
        <header><div class="jx-dirbrowser-title"><span><svg class="jx-ic"><use :href="dirBrowserTarget==='audio'?'#i-music':'#i-folder'"/></svg></span><div><h3>{{ dirBrowserTarget==='audio'?'选择音乐文件夹':'选择图片／视频文件夹' }}</h3><p>文件夹和支持的素材文件会同时显示；仅读取当前文件夹顶层内容，目录临时素材不进入我的素材。</p></div></div><button type="button" class="jx-dirbrowser-close" aria-label="关闭文件夹选择" :disabled="dirBrowserLoading" @click="closeDirectoryBrowser">×</button></header>
        <div class="jx-dirbrowser-roots"><button v-for="root in dirBrowserData?.roots||[]" :key="root.path" type="button" :title="root.path" :class="{ 'is-active':dirBrowserData?.path===root.path }" @click="browseLocalDirectory(root.path)"><svg class="jx-ic"><use href="#i-folder"/></svg>{{root.name}}</button></div>
        <div class="jx-dirbrowser-path"><button type="button" title="上一级文件夹" aria-label="上一级文件夹" :disabled="dirBrowserLoading||!dirBrowserData?.parent" @click="browseLocalDirectory(dirBrowserData.parent)">↑ 上一级</button><div><svg class="jx-ic"><use href="#i-folder"/></svg><span>{{dirBrowserData?.path||'正在读取…'}}</span></div></div>
        <div class="jx-dirbrowser-body"><div v-if="dirBrowserLoading" class="jx-dirbrowser-loading"><svg class="jx-ic jx-spin-ic"><use href="#i-loader"/></svg>正在读取文件夹内容…</div><template v-else-if="dirBrowserData"><div v-if="dirBrowserData.directories.length" class="jx-dirbrowser-section"><b>子文件夹 <small>{{dirBrowserData.directories.length}}</small></b><div class="jx-dirbrowser-list"><button v-for="d in dirBrowserData.directories" :key="d.path" type="button" class="jx-dirbrowser-dir" :title="d.path" @click="enterLocalDirectory(d)"><span><svg class="jx-ic"><use href="#i-folder"/></svg></span><b>{{d.name}}</b><i>进入 ›</i></button></div></div><div v-if="dirBrowserData.files.length" class="jx-dirbrowser-section"><b>支持的{{dirBrowserTarget==='audio'?'音乐':'图片／视频'}}文件 <small>{{dirBrowserData.files.length}}</small></b><div class="jx-dirbrowser-list is-files"><div v-for="f in dirBrowserData.files" :key="f.path" class="jx-dirbrowser-file" :title="f.path"><span :class="'is-'+f.kind"><svg class="jx-ic"><use :href="f.kind==='audio'?'#i-music':f.kind==='video'?'#i-film':'#i-image'"/></svg></span><b>{{f.name}}</b><small>{{dirSize(f.size)}}</small></div></div></div><div v-if="!dirBrowserData.directories.length&&!dirBrowserData.files.length" class="jx-dirbrowser-empty"><svg class="jx-ic"><use href="#i-folder"/></svg><b>当前文件夹里没有子文件夹或支持的素材</b><small>可以点击「上一级」或左侧快捷位置继续查找；支持图片 JPG/PNG/WebP/BMP、视频 MP4/MOV/MKV/WebM、音乐 MP3/WAV/M4A/FLAC。</small></div></template></div>
        <footer><div><span>将读取：</span><b :title="dirBrowserData?.path">{{dirBrowserData?.path||'—'}}</b></div><button type="button" class="jx-dirbrowser-cancel" :disabled="dirBrowserLoading" @click="closeDirectoryBrowser">取消</button><button type="button" class="jx-dirbrowser-confirm" :disabled="dirBrowserLoading||!dirBrowserData?.path" @click="confirmLocalDirectory">选择当前文件夹并读取</button></footer>
      </section>
    </div>
  </Transition>
</Teleport>
</template>
