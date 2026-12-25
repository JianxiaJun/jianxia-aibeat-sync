<script setup lang="ts">
import { computed } from 'vue'
import { useJxProjectStore } from '@/stores/useJxProjectStore'

/** Compact real VRAM usage meter shared by every bottom status bar. */
const store = useJxProjectStore()
const totalMb = computed(() => store.health?.vram_total_mb ?? null)
const freeMb = computed(() => store.health?.vram_free_mb ?? null)
const usedMb = computed(() => totalMb.value != null && freeMb.value != null ? Math.max(0, totalMb.value - freeMb.value) : null)
const totalGb = computed(() => totalMb.value != null ? (totalMb.value / 1024).toFixed(1) : '—')
const usedGb = computed(() => usedMb.value != null ? (usedMb.value / 1024).toFixed(1) : '—')
const percent = computed(() => totalMb.value && usedMb.value != null ? Math.max(0, Math.min(100, (usedMb.value / totalMb.value) * 100)) : 0)
const title = computed(() => totalMb.value == null ? '等待本地引擎上报显存' : `显存已用 ${usedGb.value} GB / 共 ${totalGb.value} GB（${percent.value.toFixed(0)}%）${store.health?.device_name ? ' · ' + store.health.device_name : ''}`)
</script>

<template>
  <span class="ref-vram-meter" :title="title" aria-label="显存使用进度">
    <span class="ref-vram-label">VRAM</span>
    <span class="ref-vram-track"><i :style="{ width: `${percent}%` }"></i></span>
    <b>{{ usedGb }} / {{ totalGb }} GB</b>
  </span>
</template>
