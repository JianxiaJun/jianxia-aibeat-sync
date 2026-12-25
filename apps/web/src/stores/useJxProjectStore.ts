import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import {
  jxApi, type AnalysisResult, type AspectName, type AudioAsset, type BeatPreset, type CreateMode, type DetectMode,
  type HealthInfo, type JobView, type LibraryAsset, type LightFxDirection, type LightFxMode, type LutName, type MediaAsset, type PulseTransitionMode, type RhythmMode, type SortName, type TransitionName,
} from '@/api/jxClient'
import { showToast } from '@/composables/useJxToast'
import { useJxJobStore } from './useJxJobStore'
import { useJxPreferencesStore } from './useJxPreferencesStore'

export const JX_ASPECTS: Record<AspectName, { ratio: string; res: string; footer: string; width: number; height: number }> = {
  portrait: { ratio: '9:16', res: '1080 × 1920', footer: '1080P', width: 1080, height: 1920 },
  landscape: { ratio: '16:9', res: '1920 × 1080', footer: '1080P', width: 1920, height: 1080 },
  square: { ratio: '1:1', res: '1280 × 1280', footer: '1280P', width: 1280, height: 1280 },
}

export const JX_LUTS: { id: LutName; name: string; en: string; code: string; swatch: string; filter: string }[] = [
  { id: 'none', name: '原片直出', en: 'Original', code: 'ORIGINAL', swatch: 'linear-gradient(135deg,#c7cede,#66718c 55%,#2c344b)', filter: 'none' },
  { id: 'cinema', name: '电影青橙', en: 'Cinema', code: 'CINEMA 01', swatch: 'linear-gradient(135deg,#ffbd76,#365f9d 55%,#18254c)', filter: 'saturate(1.12) contrast(1.06) sepia(.08)' },
  { id: 'warm', name: '胶片暖调', en: 'Film', code: 'FILM 02', swatch: 'linear-gradient(135deg,#ffe0a8,#d18d67 55%,#754b3d)', filter: 'sepia(.24) saturate(1.16) contrast(1.03) brightness(1.04)' },
  { id: 'neon', name: '霓虹夜色', en: 'Neon', code: 'NEON 03', swatch: 'linear-gradient(135deg,#ff58d2,#7454ff 55%,#163b9e)', filter: 'saturate(1.34) contrast(1.09) hue-rotate(-8deg)' },
  { id: 'forest', name: '森系清透', en: 'Forest', code: 'FOREST 04', swatch: 'linear-gradient(135deg,#c5ffd9,#56bba1 55%,#1e6b70)', filter: 'saturate(1.1) brightness(1.05) contrast(.98)' },
  { id: 'ice', name: '冰蓝电音', en: 'Ice Pulse', code: 'ICE 05', swatch: 'linear-gradient(135deg,#e8fbff,#56c8ff 38%,#1a4fcf 68%,#071a55)', filter: 'saturate(1.09) contrast(1.08) brightness(1.02) hue-rotate(8deg)' },
  { id: 'blackgold', name: '黑金舞台', en: 'Black Gold', code: 'GOLD 06', swatch: 'linear-gradient(135deg,#fff0b8,#e0a84a 35%,#5a3518 62%,#08070a)', filter: 'saturate(1.12) contrast(1.2) sepia(.12) brightness(.98)' },
  { id: 'sakura', name: '樱粉柔光', en: 'Sakura Glow', code: 'SAKURA 07', swatch: 'linear-gradient(135deg,#fff3f7,#ffb6d0 42%,#d590c7 70%,#7c6ca8)', filter: 'saturate(.9) brightness(1.08) contrast(.92) sepia(.08)' },
  { id: 'sunset', name: '日落珊瑚', en: 'Sunset Coral', code: 'SUNSET 08', swatch: 'linear-gradient(135deg,#ffd28a,#ff805e 40%,#d55290 70%,#593a91)', filter: 'saturate(1.15) contrast(1.06) sepia(.12) hue-rotate(-8deg)' },
  { id: 'midnight', name: '午夜蓝调', en: 'Blue Hour', code: 'BLUE 09', swatch: 'linear-gradient(135deg,#d7eaff,#5a8fd8 38%,#17346d 70%,#081329)', filter: 'saturate(.84) contrast(1.08) hue-rotate(8deg) brightness(.96)' },
  { id: 'lime', name: '青柠氧气', en: 'Lime Air', code: 'LIME 10', swatch: 'linear-gradient(135deg,#f3ffd7,#b8ef63 38%,#52cfa5 70%,#177a83)', filter: 'saturate(1.12) brightness(1.08) contrast(1.03)' },
  { id: 'vintage', name: '复古褪色', en: 'Vintage Fade', code: 'FADE 11', swatch: 'linear-gradient(135deg,#f5e6c8,#c6a678 40%,#967f69 68%,#51483f)', filter: 'saturate(.82) contrast(.9) sepia(.18) brightness(1.05)' },
  { id: 'mono', name: '银盐黑白', en: 'Mono Film', code: 'MONO 12', swatch: 'linear-gradient(135deg,#fafafa,#a8a8a8 40%,#525252 68%,#0a0a0a)', filter: 'grayscale(1) contrast(1.2)' },
  { id: 'random', name: '随机出片', en: 'Random Mix', code: 'MIX 13', swatch: 'conic-gradient(from 210deg,#ffbd76,#ff7a72,#ff58d2,#7454ff,#56c8ff,#56bba1,#b8ef63,#ffe0a8,#ffbd76)', filter: 'none' },
]

export const JX_TRANSITIONS: { id: TransitionName; label: string; icon: string; title: string }[] = [
  { id: 'none', label: '硬切', icon: 'cut', title: '不做转场：上一镜结束的下一帧直接切换，最干脆' },
  { id: 'random', label: '随机', icon: 'shuffle', title: '从 23 种转场中随机组合（含 16 种扩展特效）' },
  { id: 'fade', label: '淡化', icon: 'fade', title: '淡入淡出' },
  { id: 'slideleft', label: '左滑', icon: 'arrow-left', title: '画面向左滑动' },
  { id: 'slideright', label: '右滑', icon: 'arrow-right', title: '画面向右滑动' },
  { id: 'slideup', label: '上滑', icon: 'arrow-up', title: '画面向上滑动' },
  { id: 'zoom', label: '放大', icon: 'zoom', title: '推近放大' },
  { id: 'dissolve', label: '溶解', icon: 'dissolve', title: '颗粒溶解' },
  { id: 'blur', label: '模糊', icon: 'blur', title: '横向模糊过渡' },
  { id: 'wipeleft', label: '左擦除', icon: 'arrow-left', title: '左擦除 · 新画面沿水平方向擦除旧画面' },
  { id: 'wiperight', label: '右擦除', icon: 'arrow-right', title: '右擦除 · 新画面沿相反水平方向擦除旧画面' },
  { id: 'wipeup', label: '上擦除', icon: 'arrow-up', title: '上擦除 · 新画面自下而上擦除旧画面' },
  { id: 'wipedown', label: '下擦除', icon: 'arrow-down', title: '下擦除 · 新画面自上而下擦除旧画面' },
  { id: 'smoothleft', label: '平滑左移', icon: 'arrow-left', title: '平滑推移 · 带柔和阻尼地向左切换' },
  { id: 'smoothright', label: '平滑右移', icon: 'arrow-right', title: '平滑推移 · 带柔和阻尼地向右切换' },
  { id: 'smoothup', label: '平滑上移', icon: 'arrow-up', title: '平滑推移 · 带柔和阻尼地向上切换' },
  { id: 'smoothdown', label: '平滑下移', icon: 'arrow-down', title: '平滑推移 · 带柔和阻尼地向下切换' },
  { id: 'circleopen', label: '圆形展开', icon: 'circle-open', title: '图形转场 · 新画面从中心圆形扩散展开' },
  { id: 'circleclose', label: '圆形收束', icon: 'circle-close', title: '图形转场 · 画面向中心圆形收拢后换镜' },
  { id: 'radial', label: '径向扫描', icon: 'radial', title: '图形转场 · 以旋转径向方式扫入新画面' },
  { id: 'pixelize', label: '像素化', icon: 'pixelize', title: '质感转场 · 画面碎裂成像素块后切换，适合电子与霓虹' },
  { id: 'fadewhite', label: '白闪', icon: 'flash', title: '闪切转场 · 经过高亮白场闪切到新画面，适合强重拍' },
  { id: 'fadeblack', label: '黑场过渡', icon: 'fadeblack', title: '闪切转场 · 先沉入黑场再从黑场显现新画面' },
  { id: 'distance', label: '迷离虚化', icon: 'distance', title: '氛围转场 · 画面模糊拉远后逐渐接近新画面' },
  { id: 'fadegrays', label: '灰度消融', icon: 'fadegrays', title: '氛围转场 · 褪色到灰度再溶入新画面' },
]

export const JX_CORE_TRANSITION_IDS = ['none', 'random', 'fade', 'slideleft', 'slideright', 'slideup', 'zoom', 'dissolve', 'blur']
export const JX_TRANSITION_CATEGORIES: { id: string; label: string; ids: TransitionName[] }[] = [
  { id: 'wipe', label: '擦除', ids: ['wipeleft', 'wiperight', 'wipeup', 'wipedown'] },
  { id: 'smooth', label: '平滑推移', ids: ['smoothleft', 'smoothright', 'smoothup', 'smoothdown'] },
  { id: 'shape', label: '图形', ids: ['circleopen', 'circleclose', 'radial'] },
  { id: 'texture', label: '质感', ids: ['pixelize'] },
  { id: 'flash', label: '闪切', ids: ['fadewhite', 'fadeblack'] },
  { id: 'atmosphere', label: '氛围', ids: ['distance', 'fadegrays'] },
]

export const JX_LIGHT_FX: { id: LightFxMode; label: string; tag: string; desc: string; icon: string }[] = [
  { id: 'off', label: '关闭', tag: '原始调色', desc: '只保留 LUT 与转场，不添加动态光效', icon: 'fade' },
  { id: 'breath', label: '轻呼吸', tag: '柔光', desc: '亮部柔光缓慢呼吸，带极轻微的曝光与饱和起伏', icon: 'activity' },
  { id: 'ambient', label: '四向氛围', tag: '环绕光', desc: '上、下、左、右四边同时向画面内渗入 LUT 对应色彩的柔光', icon: 'sparkles' },
  { id: 'sweep', label: '方向扫光', tag: '行进光', desc: '一束宽而柔的彩色光从指定方向扫过画面，自动模式轮换上下左右', icon: 'arrow-right' },
  { id: 'border', label: '绕边追光', tag: '循环跑动', desc: '细光带沿圆角画框循环跑动，颜色跟随当前 LUT，带轻微节拍呼吸', icon: 'circle-open' },
  { id: 'full', label: '舞台全套', tag: '全部光效', desc: '柔光呼吸＋四向氛围＋方向扫光＋绕边追光，全部真实烧录进成片', icon: 'zap' },
]
export const JX_LIGHT_DIRECTIONS: { id: LightFxDirection; label: string; short: string; arrow: string }[] = [
  { id: 'auto', label: '自动轮换上下左右', short: '自动', arrow: '↻' },
  { id: 'down', label: '自上而下', short: '向下', arrow: '↓' },
  { id: 'up', label: '自下而上', short: '向上', arrow: '↑' },
  { id: 'right', label: '从左到右', short: '向右', arrow: '→' },
  { id: 'left', label: '从右到左', short: '向左', arrow: '←' },
]

export interface JxBeatPreset {
  id: BeatPreset
  label: string
  tag: string
  desc: string
  icon: string
  rhythm: RhythmMode
  step: number
  accent: string
}

export const JX_BEAT_PRESETS: JxBeatPreset[] = [
  { id: 'classic', label: '经典智能', tag: '随乐起伏', desc: '智能节拍 + 建议阈值，柔和转场保留呼吸感', icon: 'sparkles', rhythm: 'strength', step: 1, accent: 'blue' },
  { id: 'strong', label: '强鼓点', tag: '力量重拍', desc: '强鼓点分析，只挑高能拍点重击切换', icon: 'zap', rhythm: 'strength', step: 1, accent: 'pink' },
  { id: 'pulse', label: '极速脉冲', tag: '剪映同款硬切', desc: '持续逐拍脉冲 · 纯硬切 · 文件名顺序循环', icon: 'activity', rhythm: 'pulse', step: 1, accent: 'orange' },
  { id: 'soft', label: '慢摇氛围', tag: '两拍一换', desc: '每两拍一切，柔和溶解，留住表情与姿态', icon: 'wave', rhythm: 'pulse', step: 2, accent: 'violet' },
  { id: 'custom', label: '自定义', tag: '手动精修', desc: '自由组合检测、强度阈值、转场、排序与偏移', icon: 'sliders', rhythm: 'strength', step: 1, accent: 'gray' },
]

export const JX_PULSE_TEXTURES: { id: PulseTransitionMode; label: string; tag: string; desc: string; icon: string }[] = [
  { id: 'hard', label: '纯硬切', tag: '0% · 默认', desc: '每拍直接换镜，最干脆、最接近剪映参考', icon: 'cut' },
  { id: 'accent', label: '随机点缀', tag: '约 25%', desc: '大多数硬切，其余切点从 23 种转场随机点缀，包含全部 16 种新增效果', icon: 'sparkles' },
  { id: 'light', label: '随机轻转场', tag: '约 50%', desc: '一半硬切一半短转场，随机部分从 23 种转场中抽取，包含全部 16 种新增效果', icon: 'shuffle' },
  { id: 'full', label: '全随机', tag: '100%', desc: '每个切点都从 23 种 xfade 随机抽取，最花哨', icon: 'zap' },
  { id: 'fixed', label: '固定转场', tag: '统一氛围', desc: '全部使用下方指定的同一种转场，风格统一', icon: 'sliders' },
]

/**
 * Mirror of the engine's continuous pulse planner for instant, honest previews.
 * Render duration/count always comes from the backend timeline; this is only UI preview.
 */
export function jxPreviewPulseCuts(analysis: AnalysisResult | null, step: number, offset: number, fps: number): number[] {
  if (!analysis || !analysis.bpm || analysis.bpm <= 0 || analysis.duration <= 0) return []
  const nominal = 60 / analysis.bpm
  let sx = 0, sy = 0
  for (const b of analysis.beats) {
    const w = Math.max(0.02, b.strength)
    const a = 2 * Math.PI * b.t / nominal
    sx += w * Math.cos(a); sy += w * Math.sin(a)
  }
  const rawPhase = (sx || sy) ? ((Math.atan2(sy, sx) / (2 * Math.PI)) * nominal) % nominal : 0.1
  const phase = rawPhase < 0 ? rawPhase + nominal : rawPhase
  const period = nominal * 1.005
  const minTail = Math.max(0.12, 1 / fps)
  const cuts: number[] = []
  for (let n = 0; n < Math.floor(analysis.duration / period) + 4; n += Math.max(1, step)) {
    const raw = phase + n * period + offset + 0.05
    if (raw <= 0) continue
    const t = Math.round(raw * fps) / fps
    if (t < 1 / fps - 1e-9) continue
    if (t > analysis.duration - minTail + 1e-9) break
    if (cuts.length && t <= cuts[cuts.length - 1] + 1e-6) continue
    cuts.push(t)
  }
  return cuts
}

export const useJxProjectStore = defineStore('jx-project', () => {
const jobStore = useJxJobStore()
const batchCount = ref<1 | 2 | 3 | 5>(1)
  const prefs = useJxPreferencesStore()

  const health = ref<HealthInfo | null>(null)
  const loading = ref(true)
  const bootError = ref('')
  const audio = ref<AudioAsset | null>(null)
  const media = ref<MediaAsset[]>([])
  const analysis = ref<AnalysisResult | null>(null)
  const analysisLoading = ref(false)
  const analysisError = ref('')
  const audioUploading = ref(false)
  const mediaUploading = ref(false)
  const sourcePath = ref('')
  const sourceKind = ref<'demo' | 'upload' | 'local'>('demo')

  const mode = ref<CreateMode>('image')
  const aspect = ref<AspectName>('portrait')
  const sort = ref<SortName>('random')
  const transition = ref<TransitionName>('random')
  const transitionDuration = ref(0.09)
  const lut = ref<LutName>('cinema')
  const detect = ref<DetectMode>('beat')
  const threshold = ref(0.48)
  const beatOffset = ref(0)
  const activePreset = ref<BeatPreset>('classic')
  const rhythmMode = ref<RhythmMode>('strength')
  const pulseStep = ref(1)
  const pulseTexture = ref<PulseTransitionMode>('hard')
  const fxMode = ref<LightFxMode>('off')
  const fxIntensity = ref(35)
  const fxDirection = ref<LightFxDirection>('auto')
  const pendingReframeId = ref<string | null>(null)
  const pendingLibrary = ref<{ target: string; audioIds: string[]; mediaIds: string[] } | null>(null)
  const fps = computed(() => prefs.fps)

  const activeMedia = computed(() => mode.value === 'mixed'
    ? media.value.filter(m => m.kind === 'image' || m.kind === 'video')
    : media.value.filter(m => m.kind === mode.value))
  const activeLut = computed(() => JX_LUTS.find(l => l.id === lut.value) ?? JX_LUTS[1])
  const aspectInfo = computed(() => JX_ASPECTS[aspect.value])
  const rendering = computed(() => jobStore.rendering)
  const pulseCuts = computed(() => rhythmMode.value === 'pulse' ? jxPreviewPulseCuts(analysis.value, pulseStep.value, beatOffset.value, prefs.fps) : [])
  const previewCutCount = computed(() => rhythmMode.value === 'pulse'
    ? pulseCuts.value.length
    : (analysis.value?.beats ?? []).filter(b => b.strength + 1e-9 >= threshold.value && b.t + beatOffset.value >= 0.14 && b.t + beatOffset.value <= (analysis.value?.duration ?? 0) - 0.2).length)
  const activePresetInfo = computed(() => JX_BEAT_PRESETS.find(p => p.id === activePreset.value) ?? JX_BEAT_PRESETS[JX_BEAT_PRESETS.length - 1])
  const activePulseTexture = computed(() => JX_PULSE_TEXTURES.find(t => t.id === pulseTexture.value) ?? JX_PULSE_TEXTURES[0])

  const sourceTitle = computed(() => {
    if (sourceKind.value === 'demo' && media.value.length) return '示例素材库 / 夏日旅行'
    if (sourceKind.value === 'local' && sourcePath.value) return sourcePath.value
    if (sourceKind.value === 'upload' && media.value.length) return `本地素材 · ${media.value[0].filename} 等 ${media.value.length} 项`
    return '尚未选择素材'
  })
  const sourceMeta = computed(() => {
    const items = activeMedia.value
    if (!items.length) return mode.value === 'mixed' ? '等待导入图片或视频素材' : mode.value === 'image' ? '等待导入图片素材' : '等待导入视频素材'
    const count = mode.value === 'mixed'
      ? `${items.filter(m => m.kind === 'image').length} 张图片 + ${items.filter(m => m.kind === 'video').length} 段视频`
      : mode.value === 'image' ? `${items.length} 张图片` : `${items.length} 段视频`
    const exts = Array.from(new Set(items.map(m => m.filename.split('.').pop()?.toUpperCase() || 'MEDIA'))).slice(0, 3).join(' / ')
    return `${count} · ${exts}`
  })
  const activeTransitionLabel = computed(() => JX_TRANSITIONS.find(t => t.id === transition.value)?.label ?? '随机')

  function guardRendering(): boolean {
    return !rendering.value
  }

  function invalidatePreview() {
    if (guardRendering()) jobStore.clearResult()
  }

  function markCustom() {
    if (activePreset.value !== 'custom') activePreset.value = 'custom'
  }

  async function applyPreset(id: BeatPreset): Promise<void> {
    if (!guardRendering() || analysisLoading.value) return
    if (id === 'custom') { markCustom(); return }
    activePreset.value = id
    beatOffset.value = 0
    invalidatePreview()
    if (id === 'classic' || id === 'strong') {
      rhythmMode.value = 'strength'
      pulseStep.value = 1
      pulseTexture.value = 'hard'
      sort.value = 'random'
      transition.value = 'random'
      transitionDuration.value = 0.09
      detect.value = id === 'strong' ? 'strong' : 'beat'
      const cached = analysis.value && analysis.value.audio_id === audio.value?.id && analysis.value.mode === detect.value
      if (cached) threshold.value = Math.max(0.2, Math.min(0.9, Number(analysis.value!.suggested_threshold.toFixed(2))))
      else await runAnalysis(true)
      return
    }
    if (id === 'pulse') {
      rhythmMode.value = 'pulse'
      pulseStep.value = 1
      pulseTexture.value = 'hard'
      sort.value = 'name'
      transition.value = 'none'
      transitionDuration.value = 0.07
    } else if (id === 'soft') {
      rhythmMode.value = 'pulse'
      pulseStep.value = 2
      pulseTexture.value = 'fixed'
      sort.value = 'random'
      transition.value = 'dissolve'
      transitionDuration.value = 0.18
    }
    // Pulse only needs BPM + phase. Reuse the already analyzed track; only analyze if absent.
    if (!analysis.value && audio.value) await runAnalysis(false)
  }

  async function initialize() {
    loading.value = true
    bootError.value = ''
    try {
      // Start with a clean creative workspace. Demo audio/media stay in the shared backend
      // library for other modules and regression fixtures, but beat creation no longer
      // preloads sample materials or pretends there is a sample film.
      health.value = await jxApi.health()
      audio.value = null
      media.value = []
      analysis.value = null
      analysisError.value = ''
      sourceKind.value = 'upload'
      sourcePath.value = ''
      loading.value = false
      // Refresh health once shortly after startup so background GPU warmup telemetry appears.
      jxApi.health().then(v => { health.value = v }).catch(() => undefined)
    } catch (exc) {
      loading.value = false
      bootError.value = exc instanceof Error ? exc.message : String(exc)
      showToast(bootError.value, { duration: 5000 })
    }
  }

  async function runAnalysis(resetThreshold = true) {
    if (!audio.value || analysisLoading.value) return
    const requestedAudio = audio.value.id
    const requestedMode = detect.value
    analysisLoading.value = true
    analysisError.value = ''
    invalidatePreview()
    try {
      const result = await jxApi.analyze(requestedAudio, requestedMode)
      if (!audio.value || audio.value.id !== requestedAudio || detect.value !== requestedMode) return
      analysis.value = result
      if (resetThreshold) {
        threshold.value = Math.max(0.2, Math.min(0.9, Number(result.suggested_threshold.toFixed(2))))
        beatOffset.value = 0
      }
      if (result.warning) showToast(result.warning, { duration: 4500 })
    } catch (exc) {
      analysis.value = null
      analysisError.value = exc instanceof Error ? exc.message : String(exc)
      showToast(analysisError.value, { duration: 5000 })
    } finally {
      analysisLoading.value = false
    }
  }

  async function selectAudio(file: File, intoLibrary = true) {
    if (!guardRendering() || audioUploading.value) return
    audioUploading.value = true
    invalidatePreview()
    analysis.value = null
    try {
      let asset: AudioAsset
      if (intoLibrary) {
        const response = await jxApi.uploadLibraryFiles([file])
        const imported = response.imported.find((item: any) => item.kind === 'audio')
        if (!imported) throw new Error(response.rejected[0]?.reason || '音频导入失败')
        asset = imported as AudioAsset
      } else {
        // Directory-chosen files stay local to this mode and are deliberately not added to My Assets.
        asset = await jxApi.uploadAudio(file)
      }
      audio.value = asset
      showToast(`音乐已导入：${asset.filename}，开始分析节拍`, { success: true })
      await runAnalysis(true)
    } catch (exc) {
      showToast(exc instanceof Error ? exc.message : String(exc), { duration: 5000 })
    } finally {
      audioUploading.value = false
    }
  }

  /** Switch to an already persisted library audio without re-uploading it. */
  async function selectAudioAsset(asset: AudioAsset) {
    if (!guardRendering() || audioUploading.value || analysisLoading.value) return
    if (audio.value?.id === asset.id && analysis.value?.audio_id === asset.id && analysis.value.mode === detect.value) return
    invalidatePreview()
    analysis.value = null
    analysisError.value = ''
    audio.value = { ...asset, kind: 'audio' }
    showToast(`已选择音乐：${asset.filename}，开始分析节拍`, { success: true })
    await runAnalysis(true)
  }

  async function addMediaFiles(files: File[], intoLibrary = true) {
    if (!guardRendering() || !files.length || mediaUploading.value) return
    mediaUploading.value = true
    try {
      let accepted: MediaAsset[]; let rejected: { filename: string; reason?: string }[]
      if (intoLibrary) {
        const response = await jxApi.uploadLibraryFiles(files)
        accepted = response.imported.filter((item: any) => item.kind === 'image' || item.kind === 'video') as MediaAsset[]
        rejected = response.rejected
      } else {
        // Directory choice is a mode-local source and must not appear in My Assets.
        const response = await jxApi.uploadMedia(files)
        accepted = response.items; rejected = response.rejected
      }
      invalidatePreview()
      if (sourceKind.value === 'demo') {
        media.value = []
        sourceKind.value = 'upload'
      }
      const existing = new Set(media.value.map(m => m.id))
      for (const item of accepted) if (!existing.has(item.id)) media.value.push(item)
      const kinds = new Set(accepted.map(i => i.kind))
      if (kinds.size > 1) mode.value = 'mixed'
      else if (kinds.size === 1 && mode.value !== 'mixed') mode.value = accepted[0].kind
      sourceKind.value = 'upload'
      const skipped = rejected.length ? `，跳过 ${rejected.length} 个` : ''
      showToast(`${intoLibrary ? '已分类导入我的素材' : '已读取目录素材'} ${accepted.length} 个${skipped}`, { success: true })
    } catch (exc) {
      showToast(exc instanceof Error ? exc.message : String(exc), { duration: 5000 })
    } finally {
      mediaUploading.value = false
    }
  }

  async function addLibraryMediaAsset(assetId: string) {
    if (!assetId || !guardRendering() || mediaUploading.value) return
    try {
      const scan = await jxApi.libraryItems()
      const item = scan.items.find(a => a.id === assetId)
      if (!item || (item.kind !== 'image' && item.kind !== 'video')) throw new Error('该素材已不在我的素材中')
      invalidatePreview()
      if (sourceKind.value === 'demo') { media.value = []; sourceKind.value = 'upload' }
      if (!media.value.some(m => m.id === item.id)) media.value.push({ id: item.id, kind: item.kind, filename: item.filename, size: item.size, source: item.source as MediaAsset['source'] })
      const kinds = new Set(media.value.map(m => m.kind))
      mode.value = kinds.size > 1 ? 'mixed' : (media.value[0]?.kind === 'video' ? 'video' : 'image')
      sourceKind.value = 'upload'; sourcePath.value = ''
      showToast(`已从我的素材选择：${item.filename}`, { success: true })
    } catch (exc) { showToast(exc instanceof Error ? exc.message : String(exc), { duration: 4500 }) }
  }

  async function scanMediaFolder(path: string) {
    if (!guardRendering() || !path.trim() || mediaUploading.value) return
    mediaUploading.value = true
    try {
      const response = await jxApi.scanFolder(path.trim())
      invalidatePreview()
      media.value = response.items
      sourceKind.value = 'local'
      sourcePath.value = path.trim()
      const kinds = new Set(response.items.map(i => i.kind))
      if (kinds.size > 1) mode.value = 'mixed'
      else if (kinds.size === 1 && mode.value !== 'mixed') mode.value = response.items[0].kind
      showToast(`已读取文件夹：${response.items.length} 个可用素材`, { success: true })
      return true
    } catch (exc) {
      showToast(exc instanceof Error ? exc.message : String(exc), { duration: 5000 })
      return false
    } finally {
      mediaUploading.value = false
    }
  }

  function setMode(next: CreateMode) {
    if (!guardRendering() || mode.value === next) return
    mode.value = next
    invalidatePreview()
  }
  function setAspect(next: AspectName) {
    if (!guardRendering() || aspect.value === next) return
    aspect.value = next
    invalidatePreview()
  }
  function setSort(next: SortName) {
    if (!guardRendering() || sort.value === next) return
    sort.value = next
    markCustom()
    invalidatePreview()
  }
  function setFxMode(next: LightFxMode) {
    if (!guardRendering() || fxMode.value === next) return
    fxMode.value = next
    invalidatePreview()
  }
  function setFxIntensity(next: number) {
    if (!guardRendering()) return
    const value = Math.max(0, Math.min(100, Math.round(Number(next) / 5) * 5))
    if (fxIntensity.value === value) return
    fxIntensity.value = value
    invalidatePreview()
  }
  function setFxDirection(next: LightFxDirection) {
    if (!guardRendering() || fxDirection.value === next) return
    fxDirection.value = next
    invalidatePreview()
  }
  function setTransition(next: TransitionName) {
    if (!guardRendering() || transition.value === next) return
    transition.value = next
    if (rhythmMode.value === 'pulse') {
      pulseTexture.value = next === 'none' ? 'hard' : next === 'random' ? 'full' : 'fixed'
      invalidatePreview()
      return
    }
    markCustom()
    invalidatePreview()
  }
  function setTransitionDuration(next: number) {
    if (!guardRendering() || transition.value === 'none') return
    transitionDuration.value = Math.max(0.03, Math.min(0.25, Number(next.toFixed(2))))
    markCustom()
    invalidatePreview()
  }
  function setLut(next: LutName) {
    if (!guardRendering() || lut.value === next) return
    lut.value = next
    invalidatePreview()
  }
  async function setDetect(next: DetectMode) {
    if (!guardRendering() || detect.value === next) return
    detect.value = next
    markCustom()
    invalidatePreview()
    await runAnalysis(true)
  }
  function setThreshold(next: number) {
    if (!guardRendering()) return
    threshold.value = Math.max(0.05, Math.min(0.98, next))
    markCustom()
    if (jobStore.result) jobStore.clearResult()
  }
  function setBeatOffset(next: number) {
    if (!guardRendering()) return
    beatOffset.value = Math.max(-0.5, Math.min(0.5, Number(next)))
    markCustom()
    invalidatePreview()
  }

  function setPulseTexture(next: PulseTransitionMode) {
    if (!guardRendering() || rhythmMode.value !== 'pulse') return
    pulseTexture.value = next
    if (next === 'hard') transition.value = 'none'
    else if (next === 'fixed') {
      if (transition.value === 'none' || transition.value === 'random') transition.value = 'dissolve'
    } else transition.value = 'random'
    invalidatePreview()
  }

  function setPulseFixedEffect(next: Exclude<TransitionName, 'none' | 'random'>) {
    if (!guardRendering() || rhythmMode.value !== 'pulse') return
    pulseTexture.value = 'fixed'
    transition.value = next
    invalidatePreview()
  }

  function setPulseTransitionDuration(next: number) {
    if (!guardRendering() || rhythmMode.value !== 'pulse') return
    transitionDuration.value = Math.max(0.03, Math.min(0.15, Number(next.toFixed(2))))
    invalidatePreview()
  }

  async function generate(): Promise<boolean> {
    if (!audio.value) {
      showToast('请先选择或上传一首音乐')
      return false
    }
    if (!activeMedia.value.length) {
      showToast(mode.value === 'mixed' ? '请先选择图片和视频素材' : mode.value === 'image' ? '请先选择图片素材' : '请先选择视频素材')
      return false
    }
    if (mode.value === 'mixed') {
      const kinds = new Set(activeMedia.value.map(m => m.kind))
      const missing = [kinds.has('image') ? '' : '图片', kinds.has('video') ? '' : '视频'].filter(Boolean)
      if (missing.length) {
        showToast(`混合卡点需要同时包含图片和视频素材：当前缺少${missing.join('、')}，请补充后再生成`, { duration: 4200 })
        return false
      }
    }
    if (analysisLoading.value) {
      showToast('节拍分析仍在进行，请稍候')
      return false
    }
    const count = batchCount.value
    const sourceAudio = audio.value
    const audioFilename = sourceAudio.filename
    const batchId = `card_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`
    const base = {
      audio_id: sourceAudio.id,
      media_ids: activeMedia.value.map(m => m.id),
      mode: mode.value,
      aspect: aspect.value,
      fps: prefs.fps,
      transition: transition.value,
      transition_duration: transitionDuration.value,
      threshold: threshold.value,
      beat_offset: beatOffset.value,
      lut: lut.value,
      sort: sort.value,
      detect_mode: detect.value,
      beat_preset: activePreset.value,
      rhythm_mode: rhythmMode.value,
      pulse_step: pulseStep.value,
      pulse_transition_mode: rhythmMode.value === 'pulse' ? pulseTexture.value : null,
      fx_mode: fxMode.value,
      fx_intensity: fxIntensity.value,
      fx_direction: fxDirection.value,
    }
    const tasks = Array.from({ length: count }, (_, i) => ({
      ...base,
      seed: count === 1 ? null : Math.floor(Math.random() * 2147483646) + 1,
      batch_id: batchId,
      batch_name: `卡点创作 · ${activePresetInfo.value.label} · ${activeLut.value.name}${count > 1 ? ` · 共${count}份` : ''}`,
      batch_index: i + 1,
      task_title: `${count > 1 ? `第${i + 1}/${count}份 · ` : ''}${activePresetInfo.value.label} · ${activeLut.value.name} · ${audioFilename}`,
    }))
    return (await jobStore.enqueueRenderBatch(tasks)).length === count
  }

  function restoreFromHistory(source: JobView): boolean {
    if (rendering.value || !jobStore.adoptResult(source) || !source.result) return false
    // Keep the parameter rail consistent with the archived render being previewed.
    aspect.value = source.result.aspect
    mode.value = source.result.mode
    lut.value = source.result.lut
    activePreset.value = source.result.beat_preset ?? 'custom'
    rhythmMode.value = source.result.rhythm_mode ?? (source.result.transition_requested === 'none' ? 'pulse' : 'strength')
    pulseStep.value = source.result.pulse_step ?? 1
    pulseTexture.value = source.result.pulse_transition_mode ?? (source.result.hard_cut || source.result.transition_requested === 'none' ? 'hard' : source.result.transition_requested === 'random' ? 'full' : 'fixed')
    if (source.result.transition_requested) transition.value = source.result.transition_requested as TransitionName
    fxMode.value = source.result.fx?.mode ?? 'off'
    fxIntensity.value = source.result.fx?.intensity ?? 35
    fxDirection.value = source.result.fx?.direction ?? 'auto'
    return true
  }
  function offerReframeVideo(assetId: string) { pendingReframeId.value = assetId }
  function offerLibraryAssets(target: string, audioIds: string[], mediaIds: string[]) { pendingLibrary.value = { target, audioIds: [...audioIds], mediaIds: [...mediaIds] } }
  function takeLibraryAssets(target: string) {
    if (pendingLibrary.value?.target !== target) return null
    const value = pendingLibrary.value
    pendingLibrary.value = null
    return value
  }
  async function adoptLibraryAssets(audioIds: string[], mediaIds: string[]): Promise<string | null> {
    if (rendering.value) return '当前正在渲染，请稍后再导入'
    try {
      const { items } = await jxApi.listAssets()
      const byId = new Map(items.map(item => [item.id, item]))
      const pickedMedia = mediaIds.map(id => byId.get(id)).filter((item): item is LibraryAsset => Boolean(item && (item.kind === 'image' || item.kind === 'video')))
      const pickedAudio = audioIds.map(id => byId.get(id)).find(item => item?.kind === 'audio')
      if (pickedAudio) {
        audio.value = { id: pickedAudio.id, kind: 'audio', filename: pickedAudio.filename, size: pickedAudio.size }
        await runAnalysis(true)
      }
      if (pickedMedia.length) {
        media.value = pickedMedia.map(item => ({ id: item.id, kind: item.kind as 'image' | 'video', filename: item.filename, size: item.size, source: (item.source || 'upload') as MediaAsset['source'] }))
        const kinds = new Set(pickedMedia.map(item => item.kind))
        mode.value = kinds.size > 1 ? 'mixed' : kinds.has('video') ? 'video' : 'image'
        sourceKind.value = 'upload'; sourcePath.value = ''
      }
      jobStore.clearResult()
      return null
    } catch (exc) { return exc instanceof Error ? exc.message : String(exc) }
  }
  function takePendingReframe(): string | null {
    const id = pendingReframeId.value
    pendingReframeId.value = null
    return id
  }
  async function adoptReframeVideo(assetId: string): Promise<boolean> {
    if (rendering.value) return false
    try {
      const { items } = await jxApi.listAssets('video')
      const found = items.find(item => item.id === assetId)
      if (!found) return false
      media.value = [{ id: found.id, kind: 'video', filename: found.filename, size: found.size, source: found.source as MediaAsset['source'] }]
      mode.value = 'video'
      sourceKind.value = 'local'
      sourcePath.value = `画幅重构 · ${found.filename}`
      jobStore.clearResult()
      pendingReframeId.value = null
      return true
    } catch { return false }
  }

  return {
    health, loading, bootError, audio, media, analysis, analysisLoading, analysisError,
    audioUploading, mediaUploading, sourcePath, sourceKind, mode, aspect, sort, transition,
    transitionDuration, lut, detect, threshold, beatOffset, fps, activeMedia, activeLut, aspectInfo, rendering,
    activePreset, rhythmMode, pulseStep, pulseTexture, fxMode, fxIntensity, fxDirection, pulseCuts, previewCutCount, activePresetInfo, activePulseTexture,
    sourceTitle, sourceMeta, activeTransitionLabel, pendingReframeId, pendingLibrary,
    batchCount, initialize, runAnalysis, applyPreset, selectAudio, selectAudioAsset, addMediaFiles, scanMediaFolder,
    setMode, setAspect, setSort, setTransition, setTransitionDuration, setLut, setDetect, setThreshold, setBeatOffset, setPulseTexture, setPulseFixedEffect, setPulseTransitionDuration, setFxMode, setFxIntensity, setFxDirection, generate, restoreFromHistory, offerReframeVideo, takePendingReframe, adoptReframeVideo, offerLibraryAssets, takeLibraryAssets, adoptLibraryAssets, addLibraryMediaAsset,
  }
})
