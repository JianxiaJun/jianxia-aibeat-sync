<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import type { JobView } from '@/api/jxClient'

/**
 * Bottom status-bar task meter, modelled after Jianxia HD Restore's elapsed-time bar.
 * Backend progress is used when available; elapsed-time interpolation covers queued /
 * briefly unreported stages so the bar never sits frozen. The title exposes the ETA.
 */
const props = defineProps<{ job?: JobView | null; progress?: number }>()
const now = ref(Date.now())
let timer = 0
onMounted(() => { timer = window.setInterval(() => { now.value = Date.now() }, 400) })
onBeforeUnmount(() => window.clearInterval(timer))

const active = computed(() => props.job?.status === 'queued' || props.job?.status === 'running')
const elapsed = computed(() => active.value && props.job ? Math.max(0, Math.floor(now.value / 1000 - props.job.created_at)) : 0)
const dots = computed(() => '.'.repeat(Math.floor(now.value / 500) % 4))
const actual = computed(() => Math.max(0, Math.min(100, Number(props.progress ?? props.job?.progress ?? 0))))
const estimated = computed(() => {
  if (!active.value) return 0
  if (actual.value >= 1) return actual.value
  return Math.min(92, 5 + elapsed.value * 2.4)
})
const percent = computed(() => Math.round(estimated.value))
const remaining = computed<number | null>(() => {
  if (!active.value || actual.value < 4 || actual.value >= 99.5 || elapsed.value < 1) return null
  return Math.max(1, Math.round(elapsed.value * (100 - actual.value) / Math.max(actual.value, 1)))
})
const tip = computed(() => {
  if (!active.value || !props.job) return ''
  const phase = props.job.stage || (props.job.status === 'queued' ? '等待空闲工作线程' : '正在处理')
  const eta = remaining.value != null ? ` · 预计还需 ${remaining.value} 秒` : ''
  return `${phase} · ${percent.value}% · 已用 ${elapsed.value} 秒${eta}`
})
</script>

<template>
  <span v-if="active" class="jtx-progress" :title="tip" role="progressbar" aria-label="任务预计进度" aria-valuemin="0" aria-valuemax="100" :aria-valuenow="percent">
    <span class="jtx-progress-time">{{ elapsed }}s<span class="jtx-progress-dots">{{ dots }}</span></span>
    <span class="jtx-progress-track"><i :style="{ width: `${Math.max(3, estimated)}%` }"></i></span>
  </span>
</template>
