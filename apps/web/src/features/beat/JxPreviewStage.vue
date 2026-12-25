<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useJxProjectStore } from '@/stores/useJxProjectStore'
import { useJxJobStore } from '@/stores/useJxJobStore'
import { useJxPreferencesStore } from '@/stores/useJxPreferencesStore'
import { useJxLibraryDrop } from '@/composables/useJxLibraryDrop'
import { showToast } from '@/composables/useJxToast'
import JxBeatMap from './JxBeatMap.vue'
import JxVramMeter from './JxVramMeter.vue'
import JxTaskProgress from './JxTaskProgress.vue'

const props = defineProps<{ theme: string }>()
const store = useJxProjectStore()
const jobStore = useJxJobStore()
const prefs = useJxPreferencesStore()
const { dropActive, dropUploading, dropEnter, dropLeave, dropFiles } = useJxLibraryDrop(['audio', 'image', 'video'], async assets => {
  const audioAsset = assets.find(a => a.kind === 'audio')
  const visuals = assets.filter(a => a.kind === 'image' || a.kind === 'video')
  for (const item of visuals) await store.addLibraryMediaAsset(item.id)
  if (audioAsset) await store.selectAudioAsset(audioAsset as any)
  const parts = [visuals.length ? `${visuals.length} 个图片／视频已填入` : '', audioAsset ? `音乐 ${audioAsset.filename} 已选中并开始分析` : ''].filter(Boolean)
  if (parts.length) showToast(`拖入导入完成：${parts.join('；')}`, { success: true, duration: 3800 })
})
const { analysis, analysisLoading, aspectInfo, detect, threshold, rendering, health, mode, rhythmMode, pulseStep, pulseCuts, previewCutCount, activePresetInfo } = storeToRefs(store)
const { result, progress, stage, message } = storeToRefs(jobStore)

const stageView = ref<HTMLElement | null>(null)
const videoEl = ref<HTMLVideoElement | null>(null)
const isPlaying = ref(false)
const activeShot = ref(0)
const current = ref(0)
const speed = ref(1)

const hasResult = computed(() => Boolean(result.value))
const total = computed(() => result.value?.duration ?? analysis.value?.duration ?? 0)
const displayTotal = computed(() => total.value || 0)
const progressRatio = computed(() => displayTotal.value > 0 ? Math.max(0, Math.min(1, current.value / displayTotal.value)) : 0)
const progressStyle = computed(() => ({ '--jx-progress': `${(progressRatio.value * 100).toFixed(2)}%` }))
const ringStyle = computed(() => ({ '--jx-p': String(Math.round(progress.value)) }))
const selectedCount = computed(() => previewCutCount.value)
const bpmDisplay = computed(() => analysis.value ? String(Math.round(analysis.value.bpm)) : '—')
const tempoLabel = computed(() => {
  if (!analysis.value) return analysisLoading.value ? 'AI 正在聆听节拍…' : '等待音乐分析'
  const engine = analysis.value.engine === 'beat_this-final0' ? 'Beat This' : 'librosa'
  if (rhythmMode.value === 'pulse') return `${engine} · ${pulseStep.value === 1 ? '持续鼓点脉冲' : '两拍氛围脉冲'} · ${activePresetInfo.value.label}`
  return `${engine} · ${activePresetInfo.value.id === 'strong' ? '强鼓点模式' : '智能节拍模式'}`
})
const speedLabel = computed(() => speed.value === 1 ? '1.0×' : speed.value === 1.25 ? '1.25×' : '1.5×')
const pill = computed(() => {
  if (rendering.value) return { cls: 'is-rendering', text: jobStore.cancelRequested ? '正在取消渲染…' : `正在渲染 · ${Math.round(progress.value)}%` }
  if (result.value) return { cls: 'is-success', text: '成片已生成 · 真实渲染' }
  if (analysisLoading.value) return { cls: 'is-rendering', text: 'AI 正在分析节拍' }
  if (store.bootError) return { cls: 'is-error', text: '本地引擎离线' }
  if (store.loading) return { cls: 'is-rendering', text: '正在连接本地引擎' }
  return { cls: 'is-idle', text: '等待创作 · 请先选择音乐' }
})
const deviceLabel = computed(() => {
  if (!health.value) return '连接中'
  if (health.value.device === 'cuda') return 'CUDA:0'
  return health.value.device === 'cpu' ? 'CPU · 回退' : String(health.value.device || 'CPU').toUpperCase()
})
const estimatedCuts = computed(() => rhythmMode.value === 'pulse' ? previewCutCount.value : Math.min(previewCutCount.value, Math.max(0, (health.value?.limits.max_clips ?? 54) - 1)))
const rhythmPlan = computed(() => {
  if (rhythmMode.value === 'pulse') {
    if (pulseStep.value === 2) return '两拍一换 · 柔和溶解'
    return `每拍一切 · ${store.activePulseTexture.label}${store.pulseTexture === 'accent' ? '25%' : ''}`
  }
  if (activePresetInfo.value.id === 'strong') return `强鼓点 · 阈值 ${threshold.value.toFixed(2)}`
  if (activePresetInfo.value.id === 'custom') return `自定义 · 阈值 ${threshold.value.toFixed(2)}`
  return `智能阈值 · ${threshold.value.toFixed(2)}`
})
const statusState = computed(() => rendering.value ? `正在渲染 · ${Math.round(progress.value)}%` : result.value ? '成片已生成 · 可播放下载' : analysisLoading.value ? 'AI 正在分析节拍…' : analysis.value ? '节拍已分析 · 等待生成' : '等待创作 · 请先选择音乐')
const chipRatio = computed(() => result.value?.aspect ? ({ portrait: '9:16', landscape: '16:9', square: '1:1' }[result.value.aspect]) : aspectInfo.value.ratio)
const chipRes = computed(() => result.value ? `${result.value.width} × ${result.value.height}` : aspectInfo.value.res)
const chipFps = computed(() => result.value?.fps ?? prefs.fps)
const ffmpegBadge = computed(() => {
  const v = health.value?.ffmpeg.version || ''
  const short = v.match(/^(\d+\.\d+(?:\.\d+)?)/)?.[1]
  return short ? `FFmpeg ${short}` : 'FFmpeg'
})
const renderTitle = computed(() => rendering.value ? (stage.value || '正在准备任务') : '正在准备任务')
const renderSub = computed(() => rendering.value ? (message.value || '本地引擎调度中…') : '检查画面与编码环境…')
const renderBadge2 = computed(() => `${result.value?.width ?? store.aspectInfo.width} × ${result.value?.height ?? store.aspectInfo.height}`)

function fmtTime(sec: number): string {
  const s = Math.max(0, Math.floor(sec || 0))
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}
function updateShotFromClock() {
  const dur = displayTotal.value
  const segment = Math.max(1.4, dur / 12)
  activeShot.value = Math.floor(current.value / segment) % 4
}
let rafId = 0
let lastFrame = performance.now()
function frame(now: number) {
  const dt = Math.min(0.09, Math.max(0, (now - lastFrame) / 1000))
  lastFrame = now
  if (hasResult.value) {
    // Real encoded video drives the same progress variable as the simulated stage.
    // Reading currentTime every frame keeps the blue fill / thumb smooth instead of
    // waiting for the browser's coarse timeupdate cadence, or staying at CSS fallback.
    const video = videoEl.value
    if (isPlaying.value && video && !video.paused && Number.isFinite(video.currentTime)) current.value = video.currentTime
  } else if (isPlaying.value && !rendering.value) {
    current.value += dt * speed.value
    if (current.value >= displayTotal.value) current.value %= displayTotal.value
    updateShotFromClock()
  }
  rafId = requestAnimationFrame(frame)
}

async function togglePlay() {
  if (rendering.value || !hasResult.value) return
  if (hasResult.value && videoEl.value) {
    const video = videoEl.value
    if (video.paused) {
      try { await video.play() } catch { isPlaying.value = false }
    } else {
      video.pause()
    }
    return
  }
  isPlaying.value = !isPlaying.value
  if (isPlaying.value && current.value >= displayTotal.value - 0.02) current.value = 0
}
async function tryAutoplayResult() {
  await nextTick()
  const video = videoEl.value
  if (!video) return
  try {
    video.currentTime = 0
    video.playbackRate = speed.value
    await video.play()
    isPlaying.value = true
  } catch {
    // Browsers may require a fresh user gesture for audible playback; the big play button is ready.
    isPlaying.value = false
  }
}
function onVideoTime() {
  if (videoEl.value) current.value = videoEl.value.currentTime || 0
}
function onVideoPlay() { isPlaying.value = true }
function onVideoPause() {
  if (hasResult.value) isPlaying.value = false
}
function onVideoEnded() {
  isPlaying.value = false
  current.value = result.value?.duration ?? 0
}
let seeking = false
function seekFromEvent(event: PointerEvent) {
  const target = event.currentTarget as HTMLElement
  const rect = target.getBoundingClientRect()
  const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width))
  if (hasResult.value && videoEl.value) {
    videoEl.value.currentTime = ratio * displayTotal.value
  }
  current.value = ratio * displayTotal.value
  if (!hasResult.value) updateShotFromClock()
}
function onSeekDown(event: PointerEvent) {
  if (rendering.value || !hasResult.value) return
  seeking = true
  try { (event.currentTarget as HTMLElement).setPointerCapture(event.pointerId) } catch { /* noop */ }
  seekFromEvent(event)
}
function onSeekMove(event: PointerEvent) { if (seeking) seekFromEvent(event) }
function onSeekUp(event: PointerEvent) {
  if (!seeking) return
  seeking = false
  try { (event.currentTarget as HTMLElement).releasePointerCapture(event.pointerId) } catch { /* noop */ }
}
function cycleSpeed() {
  if (rendering.value || !hasResult.value) return
  const speeds = [1, 1.25, 1.5]
  speed.value = speeds[(speeds.indexOf(speed.value) + 1) % speeds.length]
  if (videoEl.value) videoEl.value.playbackRate = speed.value
}
async function toggleFullscreen() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
    else await stageView.value?.requestFullscreen()
  } catch {
    showToast('当前预览环境未允许全屏，桌面版会直接放大预览舞台')
  }
}
const fullscreenActive = ref(false)
const fullscreenUiVisible = ref(false)
let fullscreenUiTimer = 0
const FULLSCREEN_IDLE_MS = 2600
function clearFullscreenIdleTimer() { if (fullscreenUiTimer) { window.clearTimeout(fullscreenUiTimer); fullscreenUiTimer = 0 } }
function revealFullscreenControls() {
  if (!fullscreenActive.value) return
  fullscreenUiVisible.value = true
  clearFullscreenIdleTimer()
  fullscreenUiTimer = window.setTimeout(() => { fullscreenUiVisible.value = false; fullscreenUiTimer = 0 }, FULLSCREEN_IDLE_MS)
}
function onFullscreenChange() {
  fullscreenActive.value = Boolean(stageView.value && document.fullscreenElement === stageView.value)
  if (fullscreenActive.value) revealFullscreenControls()
  else { clearFullscreenIdleTimer(); fullscreenUiVisible.value = false }
}
async function exitFullscreenPreview() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
  } catch {
    showToast('当前环境未能退出全屏，可按 Esc 返回')
  }
}

watch(() => analysis.value, (next, previous) => {
  if (next && (!previous || previous.audio_id !== next.audio_id || previous.mode !== next.mode)) {
    isPlaying.value = false
    current.value = 0
  }
})
watch(result, async next => {
  isPlaying.value = false
  speed.value = 1
  current.value = 0
  if (next) {
    await tryAutoplayResult()
  } else {
    activeShot.value = 0
    current.value = 0
  }
})
watch(rendering, value => {
  if (value) {
    isPlaying.value = false
    if (videoEl.value) videoEl.value.pause()
  }
})

onMounted(() => {
  rafId = requestAnimationFrame(frame)
  document.addEventListener('fullscreenchange', onFullscreenChange)
})
onBeforeUnmount(() => {
  cancelAnimationFrame(rafId)
  clearFullscreenIdleTimer()
  document.removeEventListener('fullscreenchange', onFullscreenChange)
})
</script>

<template>
  <main class="jx-preview" @dragenter.prevent="dropEnter" @dragleave.prevent="dropLeave" @dragover.prevent @drop.prevent="dropFiles">
    <Teleport to="body"><div v-if="dropActive" class="jx-drop-mask jx-mode-drop-mask"><div><svg class="jx-ic"><use href="#i-upload"/></svg><b>{{ dropUploading ? '正在导入我的素材并自动填充…' : '松开放入音乐或图片／视频素材' }}</b><small>音频进入我的素材→音乐并自动分析；图片、视频进入对应分类并填入卡点素材，混合拖入会自动切换混合卡点</small></div></div></Teleport>
    <div class="jx-stage-head">
      <div class="jx-stage-heading">
        <div class="ref-tool-chip"><i class="dot accent"></i><span>当前模式</span><b>{{ activePresetInfo.label }}</b></div>
        <div class="ref-tool-chip"><i class="dot"></i><span>设备</span><b>{{ deviceLabel }}</b></div>
      </div>
      <div class="jx-stage-tools">
        <span class="jx-spec-chip"><span>{{ chipRatio }}</span></span>
        <span class="jx-spec-chip"><svg class="jx-ic"><use href="#i-maximize" /></svg><span>{{ chipRes }}</span></span>
        <span class="jx-spec-chip">{{ chipFps }} FPS</span>
        <span class="jx-tool-sep"></span>
        <button type="button" class="jx-icon-btn" title="全屏预览" aria-label="全屏预览" @click="toggleFullscreen"><svg class="jx-ic"><use href="#i-maximize" /></svg></button>
      </div>
    </div>

    <section ref="stageView" class="jx-stage-view" :data-aspect="store.aspect" aria-label="成片预览舞台" @pointermove="revealFullscreenControls" @pointerdown="revealFullscreenControls">
      <button v-if="fullscreenActive" type="button" class="jx-fullscreen-exit" :class="{ 'is-visible': fullscreenUiVisible }" title="退出全屏（Esc）" aria-label="退出全屏" @click.stop="exitFullscreenPreview">
        <svg class="jx-ic" aria-hidden="true"><use href="#i-exit-fullscreen" /></svg>
      </button>
      <div class="jx-stage-glow" aria-hidden="true"></div>

      <div v-if="hasResult && result" id="jxPoster" class="jx-poster has-result" :class="{ 'is-playing': isPlaying && !rendering, 'is-rendering': rendering }" :data-aspect="store.aspect">
        <video
          ref="videoEl"
          class="jx-result-video"
          :src="result.video_url"
          playsinline
          preload="auto"
          @click="togglePlay"
          @timeupdate="onVideoTime"
          @play="onVideoPlay"
          @pause="onVideoPause"
          @ended="onVideoEnded"
        ></video>
        <button type="button" class="jx-poster-play" :aria-label="isPlaying ? '暂停预览' : '播放预览'" @click.stop="togglePlay"><svg class="jx-ic"><use href="#i-play" /></svg></button>
      </div>
      <div v-else class="jx-beat-guide">
        <div class="jx-guide-art" aria-hidden="true">
          <span class="jx-guide-tile is-left"><svg class="jx-ic"><use href="#i-image" /></svg></span>
          <span class="jx-guide-tile is-right"><svg class="jx-ic"><use href="#i-film" /></svg></span>
          <span class="jx-guide-main"><svg class="jx-ic"><use href="#i-clapper" /></svg></span>
          <span class="jx-guide-spark is-one"><svg class="jx-ic"><use href="#i-sparkles" /></svg></span>
          <span class="jx-guide-spark is-two"><svg class="jx-ic"><use href="#i-activity" /></svg></span>
        </div>
        <span class="jx-guide-eyebrow">JIANXIA AI · BEAT CREATION GUIDE</span>
        <h2>让画面，跟着每一个鼓点切换</h2>
        <p>上传或选择你的音乐与素材，AI 会分析真实节拍，把图片、视频或两者混合编排成卡点成片。<br>生成完成后的真实成片会显示在这里，不再用示例画面占位。</p>
        <div class="jx-guide-steps">
          <div class="jx-guide-step"><span class="jx-guide-step-no">1</span><div><b>准备音乐</b><small>上传 MP3 / WAV / M4A / FLAC，或从已上传音乐中选择；Beat This 自动分析 BPM 与拍点</small></div></div>
          <i class="jx-guide-arrow">→</i>
          <div class="jx-guide-step"><span class="jx-guide-step-no">2</span><div><b>导入素材 · 定风格</b><small>图片、视频或混合卡点；设置画幅、节奏、转场与 LUT</small></div></div>
          <i class="jx-guide-arrow">→</i>
          <div class="jx-guide-step"><span class="jx-guide-step-no">3</span><div><b>生成并加入队列</b><small>点击「生成并加入队列」后由本地 FFmpeg 真实渲染，完成后直接在此播放</small></div></div>
        </div>
        <div class="jx-guide-tip"><svg class="jx-ic"><use href="#i-lock" /></svg><span>素材和音乐只在本机处理，不会上传到云端</span><em>当前规格</em><b>{{ aspectInfo.ratio }} · {{ aspectInfo.res }} · {{ prefs.fps }} FPS</b></div>
      </div>

      <div v-if="rendering" class="jx-render-overlay">
        <div class="jx-render-card" role="status" aria-live="polite">
          <div class="jx-render-ring" :style="ringStyle"><span>{{ Math.round(progress) }}%</span></div>
          <div class="jx-render-copy">
            <div class="jx-render-eyebrow">JIANXIA ENGINE · REAL RENDER</div>
            <h3 class="jx-render-title">{{ renderTitle }}</h3>
            <div class="jx-render-sub">{{ renderSub }}</div>
            <div class="jx-render-badges"><span>{{ ffmpegBadge }}</span><span>{{ renderBadge2 }}</span><span>本地渲染</span></div>
            <button type="button" class="jx-cancel-btn" :disabled="jobStore.cancelRequested" @click="jobStore.cancelRender()">
              <svg v-if="jobStore.cancelRequested" class="jx-ic jx-spin-ic"><use href="#i-loader" /></svg>
              <span>{{ jobStore.cancelRequested ? '正在安全停止 FFmpeg…' : '取消渲染' }}</span>
            </button>
          </div>
        </div>
      </div>
    </section>

    <section class="jx-player" :class="{ 'is-playing': isPlaying && !rendering, 'is-player-idle': !hasResult }" aria-label="播放控制">
      <button type="button" id="jxPlayBtn" class="jx-play-btn" :disabled="!hasResult" :aria-label="isPlaying ? '暂停预览' : '播放预览'" :title="!hasResult ? '生成成片后可播放' : (isPlaying ? '暂停预览（空格）' : '播放预览（空格）')" @click="togglePlay">
        <svg class="jx-ic jx-play-ic"><use href="#i-play" /></svg>
        <svg class="jx-ic jx-pause-ic"><use href="#i-pause" /></svg>
      </button>
      <div class="jx-player-time"><b>{{ fmtTime(current) }}</b><span>/ {{ fmtTime(total) }}</span></div>
      <div class="jx-progress" :style="progressStyle" role="slider" aria-label="播放进度" :aria-disabled="!hasResult" aria-valuemin="0" :aria-valuemax="Math.floor(displayTotal)" :aria-valuenow="Math.floor(current)" :tabindex="hasResult ? 0 : -1" @pointerdown="onSeekDown" @pointermove="onSeekMove" @pointerup="onSeekUp" @pointercancel="onSeekUp">
        <div class="jx-progress-track"><div class="jx-progress-fill"></div></div>
        <div class="jx-progress-ticks" aria-hidden="true"><i v-for="n in 24" :key="n"></i></div>
        <div class="jx-progress-thumb"></div>
      </div>
      <button type="button" id="jxSpeedBtn" class="jx-speed-btn" :disabled="!hasResult" title="切换预览倍速" @click="cycleSpeed">{{ speedLabel }}</button>
      <button type="button" class="jx-icon-btn" :disabled="!hasResult" title="全屏预览" aria-label="全屏预览" @click="toggleFullscreen"><svg class="jx-ic"><use href="#i-maximize" /></svg></button>
    </section>

    <div class="ref-statusbar" aria-label="当前方案摘要">
      <span class="sb-item">输出 <b>{{ chipRes }}</b></span><i class="sb-sep"></i>
      <span class="sb-item">时长 <b>{{ fmtTime(displayTotal) }}</b></span><i class="sb-sep"></i>
      <span class="sb-item">预计切点 <b>{{ estimatedCuts }}</b></span><span class="sb-item">预计镜头 <b>{{ estimatedCuts + 1 }}</b></span><i class="sb-sep"></i>
      <span class="sb-item">BPM <b>{{ bpmDisplay }}</b></span><i class="sb-sep"></i><span class="sb-item">FPS <b>{{ prefs.fps }}</b></span><i class="sb-sep"></i>
      <span class="sb-item">节奏方案 <b>{{ rhythmPlan }}</b></span>
      <JxVramMeter />
      <JxTaskProgress :job="jobStore.job" :progress="jobStore.progress" />
      <span class="sb-state"><i></i><span>{{ statusState }}</span></span>
    </div>

    <JxBeatMap
      :peaks="analysis?.peaks ?? []"
      :beats="analysis?.beats ?? []"
      :threshold="threshold"
      :offset="store.beatOffset"
      :pulse="rhythmMode === 'pulse'"
      :pulse-cuts="pulseCuts"
      :current="current"
      :total="analysis?.duration ?? 0"
      :analyzing="analysisLoading"
      :theme="props.theme"
      @update:threshold="store.setThreshold"
    />
  </main>
</template>
