<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { BeatPoint } from '@/api/jxClient'

const props = defineProps<{
  peaks: number[]
  beats: BeatPoint[]
  threshold: number
  offset: number
  current: number
  total: number
  analyzing: boolean
  theme: string
  pulse?: boolean
  pulseCuts?: number[]
}>()
const emit = defineEmits<{ (event: 'update:threshold', value: number): void }>()

const wrap = ref<HTMLDivElement | null>(null)
const canvas = ref<HTMLCanvasElement | null>(null)
let ctx: CanvasRenderingContext2D | null = null
let chartW = 0
let chartH = 0
let resizeObserver: ResizeObserver | null = null
let dragging = false
const expanded = ref(false)
function toggleExpanded() {
  expanded.value = !expanded.value
  if (expanded.value) nextTick(() => requestAnimationFrame(resizeChart))
}

const selected = computed(() => props.beats.filter(b => b.strength + 1e-9 >= props.threshold))
const pulseCuts = computed(() => props.pulse ? (props.pulseCuts ?? []) : [])
const displayCutCount = computed(() => props.pulse ? pulseCuts.value.length : selected.value.length)
const hasData = computed(() => props.peaks.length > 1 && props.beats.length > 0 && props.total > 0)
const ticks = computed(() => {
  const total = props.total || 48
  return [0, 0.25, 0.5, 0.75, 1].map((p, i) => {
    if (i === 0) return '00:00'
    if (i === 4) return fmt(total)
    return fmt(total * p)
  })
})
function fmt(sec: number): string {
  const s = Math.max(0, Math.floor(sec))
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}
function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}
function energyAt(t: number): number {
  const arr = props.peaks
  if (!arr.length) return 0
  const idx = Math.max(0, Math.min(arr.length - 1, Math.round((t / props.total) * (arr.length - 1))))
  return arr[idx]
}
function drawChart() {
  if (!ctx || chartW < 10 || chartH < 10) return
  const padL = 7, padR = 8, padT = 11, padB = 10
  const plotW = chartW - padL - padR
  const plotH = chartH - padT - padB
  const bottom = padT + plotH
  ctx.clearRect(0, 0, chartW, chartH)

  ctx.save()
  ctx.lineWidth = 1
  ctx.strokeStyle = cssVar('--jx-chart-grid')
  ctx.setLineDash([2, 5])
  for (let i = 1; i <= 3; i++) {
    const y = padT + plotH * (i / 4)
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(chartW - padR, y); ctx.stroke()
  }
  ctx.restore()
  if (!hasData.value) return

  const arr = props.peaks
  const N = arr.length
  const xAt = (i: number) => padL + (i / (N - 1)) * plotW
  const yAt = (v: number) => padT + (1 - v) * plotH

  const areaGrad = ctx.createLinearGradient(0, padT, 0, bottom)
  areaGrad.addColorStop(0, cssVar('--jx-chart-fill-1'))
  areaGrad.addColorStop(0.56, cssVar('--jx-chart-fill-2'))
  areaGrad.addColorStop(1, cssVar('--jx-chart-fill-3'))
  ctx.beginPath()
  for (let i = 0; i < N; i++) { const x = xAt(i), y = yAt(arr[i]); if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y) }
  ctx.lineTo(chartW - padR, bottom); ctx.lineTo(padL, bottom); ctx.closePath()
  ctx.fillStyle = areaGrad; ctx.fill()

  ctx.save()
  ctx.beginPath()
  for (let i = 0; i < N; i++) { const x = xAt(i), y = yAt(arr[i]); if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y) }
  ctx.strokeStyle = cssVar('--jx-chart-line'); ctx.lineWidth = 1.9; ctx.lineJoin = 'round'; ctx.lineCap = 'round'
  ctx.shadowColor = cssVar('--jx-chart-glow'); ctx.shadowBlur = 9; ctx.stroke()
  ctx.restore()

  const dotColor = cssVar('--jx-chart-dot')
  if (!props.pulse) {
    for (const b of props.beats) {
      if (b.strength + 1e-9 >= props.threshold) continue
      const x = padL + Math.max(0, Math.min(1, (b.t + props.offset) / props.total)) * plotW
      const y = yAt(energyAt(b.t))
      ctx.beginPath(); ctx.arc(x, y, 1.45, 0, Math.PI * 2); ctx.fillStyle = dotColor; ctx.fill()
    }
  }

  const marker = cssVar('--jx-chart-marker')
  const stem = cssVar('--jx-chart-stem')
  const core = cssVar('--jx-chart-marker-core')
  const markers = props.pulse
    ? pulseCuts.value.map(t => ({ x: padL + Math.max(0, Math.min(1, t / props.total)) * plotW, y: yAt(energyAt(t)) }))
    : selected.value.map(b => ({ x: padL + Math.max(0, Math.min(1, (b.t + props.offset) / props.total)) * plotW, y: yAt(energyAt(b.t)) }))
  for (const { x, y } of markers) {
    ctx.beginPath(); ctx.moveTo(x, y + 3.5); ctx.lineTo(x, bottom - 0.5); ctx.strokeStyle = stem; ctx.lineWidth = 1; ctx.stroke()
    ctx.save(); ctx.beginPath(); ctx.arc(x, y, 3.15, 0, Math.PI * 2); ctx.fillStyle = marker; ctx.shadowColor = cssVar('--jx-chart-marker-glow'); ctx.shadowBlur = 7; ctx.fill(); ctx.restore()
    ctx.beginPath(); ctx.arc(x, y, 1.05, 0, Math.PI * 2); ctx.fillStyle = core; ctx.fill()
  }

  if (!props.pulse) {
    const ty = padT + (1 - props.threshold) * plotH
    ctx.save()
    ctx.beginPath(); ctx.moveTo(padL, ty); ctx.lineTo(chartW - padR - 35, ty)
    ctx.strokeStyle = cssVar('--jx-chart-threshold'); ctx.lineWidth = 1.3; ctx.setLineDash([4, 4]); ctx.stroke()
    ctx.restore()
    const hw = 40, hh = 19
    const hx = chartW - padR - hw
    const hy = Math.max(padT - 2, Math.min(bottom - hh + 2, ty - hh / 2))
    ctx.save(); ctx.shadowColor = 'rgba(0,0,0,.24)'; ctx.shadowBlur = 8; ctx.shadowOffsetY = 2
    ctx.fillStyle = cssVar('--jx-chart-threshold'); ctx.beginPath(); ctx.roundRect(hx, hy, hw, hh, 6); ctx.fill(); ctx.restore()
    ctx.fillStyle = cssVar('--jx-chart-handle-text'); ctx.font = '700 10px "Cascadia Mono", Consolas, monospace'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'
    ctx.fillText(props.threshold.toFixed(2), hx + hw / 2, hy + hh / 2 + 0.6)
  }

  const px = padL + Math.max(0, Math.min(1, props.current / props.total)) * plotW
  ctx.save()
  ctx.beginPath(); ctx.moveTo(px, padT - 4); ctx.lineTo(px, bottom + 2)
  ctx.strokeStyle = cssVar('--jx-chart-playhead'); ctx.lineWidth = 1.15; ctx.globalAlpha = 0.9; ctx.stroke()
  ctx.beginPath(); ctx.arc(px, padT - 4, 2.7, 0, Math.PI * 2); ctx.fillStyle = cssVar('--jx-chart-line'); ctx.fill(); ctx.restore()
}
function resizeChart() {
  if (!wrap.value || !canvas.value) return
  const rect = wrap.value.getBoundingClientRect()
  if (rect.width < 2 || rect.height < 2) return
  chartW = rect.width; chartH = rect.height
  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  canvas.value.width = Math.round(chartW * dpr); canvas.value.height = Math.round(chartH * dpr)
  ctx = canvas.value.getContext('2d')
  ctx?.setTransform(dpr, 0, 0, dpr, 0, 0)
  drawChart()
}
function thresholdFromEvent(event: PointerEvent) {
  if (!canvas.value || !hasData.value || props.analyzing || props.pulse) return
  const rect = canvas.value.getBoundingClientRect()
  const padT = 11, padB = 10
  const y = Math.max(padT, Math.min(rect.height - padB, event.clientY - rect.top))
  const next = Math.max(0.08, Math.min(0.94, 1 - (y - padT) / (rect.height - padT - padB)))
  emit('update:threshold', Number(next.toFixed(3)))
}
function onPointerDown(event: PointerEvent) {
  if (!canvas.value || !hasData.value || props.analyzing || props.pulse) return
  dragging = true
  try { canvas.value.setPointerCapture(event.pointerId) } catch { /* synthetic pointer */ }
  thresholdFromEvent(event)
  event.preventDefault()
}
function onPointerMove(event: PointerEvent) {
  if (dragging) thresholdFromEvent(event)
}
function onPointerUp(event: PointerEvent) {
  if (!dragging) return
  dragging = false
  try { canvas.value?.releasePointerCapture(event.pointerId) } catch { /* noop */ }
}

watch(() => [props.peaks, props.beats, props.threshold, props.offset, props.current, props.theme, props.analyzing, props.total, props.pulse, props.pulseCuts], () => {
  nextTick(drawChart)
})
onMounted(() => {
  resizeChart()
  if ('ResizeObserver' in window && wrap.value) {
    resizeObserver = new ResizeObserver(resizeChart)
    resizeObserver.observe(wrap.value)
  }
  window.addEventListener('resize', resizeChart)
})
onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  window.removeEventListener('resize', resizeChart)
})
</script>

<template>
  <section class="jx-beatmap" :class="{ 'is-expanded': expanded }" aria-labelledby="jxBeatTitle">
    <div class="jx-bm-head" role="button" tabindex="0" :aria-expanded="expanded" title="展开或收起节拍图谱" @click="toggleExpanded" @keydown.enter.prevent="toggleExpanded" @keydown.space.prevent="toggleExpanded">
      <div id="jxBeatTitle" class="jx-bm-title"><svg class="jx-ic"><use href="#i-activity" /></svg>节拍图谱</div>
      <span class="jx-bm-tip">{{ pulse ? '持续鼓点脉冲 · 每个金点都是一次真实切换' : '上下拖动阈值线，实时改变卡点密度' }}</span>
      <div class="jx-bm-right">
        <div class="jx-legend" aria-hidden="true"><span><i class="is-line"></i>能量曲线</span><span><i class="is-beat"></i>{{ pulse ? '脉冲切点' : '命中拍点' }}</span></div>
        <span v-if="pulse" class="jx-info-pill is-threshold" title="根据 BPM 与鼓点相位生成的持续脉冲"><svg class="jx-ic"><use href="#i-activity" /></svg>脉冲 <b>持续踩拍</b></span>
        <span v-else class="jx-info-pill is-threshold" title="当前节拍强度阈值"><svg class="jx-ic"><use href="#i-sliders" /></svg>阈值 <b>{{ threshold.toFixed(2) }}</b></span>
        <span class="jx-info-pill is-cuts" title="当前节奏方案预计的切换数量"><svg class="jx-ic"><use href="#i-zap" /></svg>{{ pulse ? '预计' : '命中' }} <b>{{ analyzing ? '—' : displayCutCount }}</b> 个切点</span>
        <span class="ref-map-toggle"><span>{{ expanded ? '收起' : '展开' }}</span><svg class="jx-ic"><use href="#i-chevdown" /></svg></span>
      </div>
    </div>
    <div ref="wrap" class="jx-chart-wrap">
      <canvas id="jxChart" ref="canvas" role="img" :aria-label="pulse ? '真实音乐能量曲线与持续脉冲切点' : '真实音乐能量曲线与节拍选中点；上下拖动调整阈值'" :class="{ 'is-pulse': pulse }" @pointerdown="onPointerDown" @pointermove="onPointerMove" @pointerup="onPointerUp" @pointercancel="onPointerUp"></canvas>
      <div v-if="analyzing" class="jx-chart-empty">
        <svg class="jx-ic jx-spin-ic"><use href="#i-loader" /></svg>
        <span>Beat This 正在聆听节拍，首次分析约需十余秒…</span>
      </div>
      <div v-else-if="!hasData" class="jx-chart-empty"><svg class="jx-ic"><use href="#i-activity" /></svg><span>选择一首音乐后，这里会出现真实的能量曲线与拍点</span></div>
    </div>
    <div class="jx-axis" aria-hidden="true"><span v-for="(label, i) in ticks" :key="i">{{ label }}</span></div>
  </section>
</template>
