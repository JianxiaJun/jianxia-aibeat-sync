<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useJxJobStore } from '@/stores/useJxJobStore'
import { JX_LUTS } from '@/stores/useJxProjectStore'
import type { JobView } from '@/api/jxClient'
import { showToast } from '@/composables/useJxToast'

const props = defineProps<{ open: boolean; embedded?: boolean }>()
const emit = defineEmits<{ (event: 'close'): void; (event: 'preview', job: JobView): void }>()
const jobStore = useJxJobStore()
const { history, historyLoading, rendering, activeQueue } = storeToRefs(jobStore)
type HistoryFilter = 'all' | 'render' | 'template' | 'vocal' | 'audio-tool' | 'scene-split' | 'reframe'
const modeFilters: { id: HistoryFilter; label: string; icon: string }[] = [
  { id: 'all', label: '全部模式', icon: 'stack' },
  { id: 'render', label: '卡点成片', icon: 'play' },
  { id: 'template', label: '模板卡点', icon: 'stack' },
  { id: 'vocal', label: '人声分离', icon: 'mic' },
  { id: 'audio-tool', label: '音频工具箱', icon: 'sliders' },
  { id: 'scene-split', label: '镜头分割', icon: 'scissors' },
  { id: 'reframe', label: '画幅重构', icon: 'crop' },
]
const activeFilter = ref<HistoryFilter>('all')
const viewMode = ref<'grid'|'list'>('grid')
const previewJob = ref<JobView|null>(null)
const previewVideo = ref<HTMLVideoElement|null>(null); const pipActive = ref(false)
let offMiniClosed: (() => void) | null = null
async function toggleMiniPlayer() {
  const video = previewVideo.value
  if (!video) { showToast('请先打开历史成片预览'); return }
  try {
    if (window.jxDesktop?.openMiniPlayer) {
      if (pipActive.value) { window.jxDesktop.closeMiniPlayer?.(); pipActive.value = false; return }
      const job = previewJob.value; const rawResult = job ? raw(job) : null; const source = rawResult?.video_url
      if (!job || !source) { showToast('当前记录没有可播放的视频地址'); return }
      const opened = await window.jxDesktop.openMiniPlayer({ src: new URL(String(source), window.location.origin).href, title: jobTitle(job), width: Number(rawResult?.width || 1080), height: Number(rawResult?.height || 1920) })
      if (opened) { pipActive.value = true; video.pause() }
      else showToast('独立小窗创建失败，请确认桌面版已重启加载最新外壳')
      return
    }
    if (document.pictureInPictureElement) { await document.exitPictureInPicture(); return }
    if (!document.pictureInPictureEnabled) { showToast('当前环境不支持小窗口播放，请使用桌面版 Chrome／Electron'); return }
    await video.requestPictureInPicture()
  } catch (exc) {
    showToast('小窗口播放启动失败：' + (exc instanceof Error ? exc.message : String(exc)), { duration: 4500 })
  }
}
function toggleHistoryView(){viewMode.value=viewMode.value==='grid'?'list':'grid';window.localStorage.setItem('jianxia-history-view',viewMode.value)}
const selectedIds = ref<string[]>([])
const deleting = ref(false)
const filterCounts = computed<Record<HistoryFilter, number>>(() => {
  const counts: Record<HistoryFilter, number> = { all: history.value.length, render: 0, template: 0, vocal: 0, 'audio-tool': 0, 'scene-split': 0, reframe: 0 }
  for (const job of history.value) if (job.kind in counts) counts[job.kind as HistoryFilter] += 1
  return counts
})
const filteredHistory = computed(() => activeFilter.value === 'all' ? history.value : history.value.filter(job => job.kind === activeFilter.value))
const selectableFiltered = computed(() => filteredHistory.value.filter(canSelect))
const selectedCount = computed(() => selectedIds.value.length)
const allFilteredSelected = computed(() => selectableFiltered.value.length > 0 && selectableFiltered.value.every(job => selectedIds.value.includes(job.id)))
function canSelect(job: JobView): boolean {
  return job.status !== 'queued' && job.status !== 'running'
}
function isSelected(job: JobView): boolean { return selectedIds.value.includes(job.id) }
function toggleSelected(job: JobView) {
  if (!canSelect(job) || deleting.value) return
  const i = selectedIds.value.indexOf(job.id)
  if (i >= 0) selectedIds.value.splice(i, 1)
  else selectedIds.value.push(job.id)
}
function toggleSelectAll() {
  if (deleting.value || !selectableFiltered.value.length) return
  if (allFilteredSelected.value) {
    const visible = new Set(selectableFiltered.value.map(job => job.id))
    selectedIds.value = selectedIds.value.filter(id => !visible.has(id))
  } else {
    selectedIds.value = Array.from(new Set([...selectedIds.value, ...selectableFiltered.value.map(job => job.id)]))
  }
}
async function removeSelected() {
  if (!selectedIds.value.length || deleting.value) return
  deleting.value = true
  try {
    const result = await jobStore.deleteHistory(selectedIds.value)
    const removed = new Set(result.deleted)
    selectedIds.value = selectedIds.value.filter(id => !removed.has(id))
  } finally { deleting.value = false }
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

const statusText: Record<string, string> = {
  succeeded: '已完成',
  failed: '失败',
  cancelled: '已取消',
  running: '渲染中',
  queued: '排队中',
}
const audioModeText: Record<string, string> = {
  composite: '综合处理', trim: '裁剪', volume: '音量调节', fade: '淡入淡出', silence_remove: '静音移除',
  pitch_tempo: '变调变速', effects: '添加特效', denoise: '降噪处理', smart_split: '智能分割',
}
function lutLabel(value: unknown): string {
  return JX_LUTS.find(entry => entry.id === value)?.name || String(value || '').toUpperCase()
}
function raw(job: JobView): Record<string, any> | null {
  return (job.result || null) as unknown as Record<string, any> | null
}
function outputMissing(job: JobView): boolean {
  return Boolean(job.output_missing)
}
function statusLabel(job: JobView): string {
  if (outputMissing(job)) return '不可播放'
  return statusText[job.status] || job.status
}
function canPreview(job: JobView): boolean {
  const r = raw(job)
  return !outputMissing(job) && job.kind === 'render' && job.status === 'succeeded' && Boolean(r?.video_url)
}
function hasThumbnail(job: JobView): boolean {
  const r = raw(job)
  return !outputMissing(job) && job.status === 'succeeded' && typeof r?.filename === 'string' && /\.(mp4|mov|mkv|webm)$/i.test(r.filename)
}
function canPlayVideo(job: JobView): boolean {
  return !outputMissing(job) && job.status === 'succeeded' && typeof raw(job)?.video_url === 'string'
}
function closeHistoryPreview() { previewJob.value = null }
function openPreviewInEditor() {
  const job = previewJob.value
  previewJob.value = null
  if (job && canPreview(job)) emit('preview', job)
}
function jobTitle(job: JobView): string {
  if (job.task_title) return job.task_title
  const r = raw(job)
  if (!r) return job.id
  if (job.kind === 'render' || job.kind === 'template') return r.filename || job.id
  if (job.kind === 'vocal') return `${r.title || '音频'} · 人声/伴奏分离`
  if (job.kind === 'audio-tool') return `${audioModeText[r.mode] || r.mode} · ${r.title || '音频'}`
  if (job.kind === 'scene-split') return `镜头分割 · ${r.inputs?.length || 0} 个视频`
  if (job.kind === 'reframe') return r.filename || job.id
  return r.filename || job.id
}
function jobIcon(job: JobView): string {
  if (job.kind === 'vocal') return '#i-mic'
  if (job.kind === 'audio-tool') return '#i-sliders'
  if (job.kind === 'scene-split') return '#i-scissors'
  if (job.kind === 'reframe') return '#i-crop'
  if (job.kind === 'template') return '#i-stack'
  return job.status === 'succeeded' ? '#i-play' : '#i-film'
}
function jobMeta(job: JobView): string {
  const r = raw(job)
  if (job.status === 'queued') {
    const position = activeQueue.value.findIndex(x => x.id === job.id && x.status === 'queued')
    return `${job.message || '等待本地引擎调度'}${position >= 0 ? ` · 第 ${position + 1} 位` : ''}`
  }
  if (job.status === 'running') return `${job.stage || '正在处理'} · ${Math.round(job.progress || 0)}% · ${job.message || ''}`
  if (outputMissing(job)) return '成片文件已不在，无法播放'
  if (!r) return job.error || job.message || '任务未完成'
  if (job.kind === 'render') return `${r.width} × ${r.height} · ${Number(r.duration || 0).toFixed(0)} 秒 · ${r.segments} 个镜头 · 渲染 ${Number(r.render_seconds || 0).toFixed(1)} 秒`
  if (job.kind === 'template') return `${r.width} × ${r.height} · ${Number(r.duration || 0).toFixed(2)} 秒 · ${r.slot_count} 个模板槽 · 渲染 ${Number(r.render_seconds || 0).toFixed(1)} 秒`
  if (job.kind === 'vocal') return `${Number(r.duration || 0).toFixed(1)} 秒 · 44.1 kHz WAV · ${r.segments?.length || 0} 组切片 · 实际 ${Number(r.elapsed_seconds || 0).toFixed(1)} 秒`
  if (job.kind === 'audio-tool') return `${r.outputs?.length || 0} 个 ${String(r.output_format || '').toUpperCase()} 文件 · 输出 ${Number(r.output_duration || 0).toFixed(2)} 秒 · ${Number(r.elapsed_seconds || 0).toFixed(2)} 秒`
  if (job.kind === 'scene-split') return `${r.inputs?.length || 0} 个视频 → ${r.total_clips} 个镜头 · 阈值 ${r.threshold} · 最短 ${r.min_scene_frames} 帧 · ${Number(r.elapsed_seconds || 0).toFixed(1)} 秒`
  if (job.kind === 'reframe') return `${r.layout_label} · ${r.source_width}×${r.source_height} → ${r.width}×${r.height} · ${Number(r.duration || 0).toFixed(2)} 秒 · 实际 ${Number(r.elapsed_seconds || 0).toFixed(1)} 秒`
  return job.message
}
function jobFoot(job: JobView): string {
    const r = raw(job)
    if (!r) return ''
    if (job.kind === 'render') {
      const fx = r.fx && r.fx.mode !== 'off' ? ` · 光效 ${r.fx.mode_label || r.fx.mode}` : ''
    if (r.beat_preset === 'pulse' && r.rhythm_mode === 'pulse') {
      const texture = ({ hard: '纯硬切', accent: '随机点缀25%', light: '随机轻转场50%', full: '全随机100%', fixed: '固定转场' } as Record<string, string>)[r.pulse_transition_mode as string] || (r.hard_cut ? '纯硬切' : '混合转场')
        return `极速脉冲 · ${texture} · ${r.segments} 个镜头 · ${lutLabel(r.lut)}${fx}`
      }
      return `${r.mode === 'image' ? '图片卡点' : r.mode === 'mixed' ? '混合卡点' : '视频卡点'} · ${r.aspect} · ${lutLabel(r.lut)}${fx}${r.output_folder ? ` · ${r.output_folder}` : ''}`
  }
  if (job.kind === 'template') return `${r.template_name || '模板卡点'} · ${r.fill_strategy || '模板填充'}${r.lut ? ` · ${lutLabel(r.lut)}` : ''}${r.output_folder ? ` · ${r.output_folder}` : ''}`
  if (job.kind === 'vocal') return `${r.engine} · 双轨分离`
  if (job.kind === 'audio-tool') return `${r.engine}`
  if (job.kind === 'scene-split') return `PySceneDetect · ${r.reencoded ? '精确重编码' : '流拷贝'}`
  if (job.kind === 'reframe') return `${r.layout_label || '画幅重构'} · ${r.source_width || '?'}×${r.source_height || '?'} → ${r.width}×${r.height}`
  return ''
}

function formatTime(epoch: number): string {
  try {
    return new Date(epoch * 1000).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })
  } catch {
    return ''
  }
}
function choose(job: JobView) {
  if (rendering.value || !canPlayVideo(job)) return
  previewJob.value = job
}
async function cancelQueuedTask(job: JobView) { await jobStore.cancelQueueTask(job.id) }
async function retryTask(job: JobView) { await jobStore.retryQueueTask(job.id) }
function onKey(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    if (previewJob.value) { previewJob.value = null; return }
    if (props.open && !props.embedded) emit('close')
  }
}
watch(() => props.open, visible => {
  if (visible) {
    previewJob.value = null
    activeFilter.value = 'all'
    selectedIds.value = []
    jobStore.loadHistory()
  }
}, { immediate: true })
watch(history, items => {
  const valid = new Set(items.filter(canSelect).map(job => job.id))
  selectedIds.value = selectedIds.value.filter(id => valid.has(id))
})
 onMounted(() => { document.addEventListener('keydown', onKey); offMiniClosed = window.jxDesktop?.onMiniClosed?.(() => { pipActive.value = false }) || null; const saved=window.localStorage.getItem('jianxia-history-view'); if(saved==='grid'||saved==='list')viewMode.value=saved })
onBeforeUnmount(() => { document.removeEventListener('keydown', onKey); offMiniClosed?.() })
</script>

<template>
  <Teleport to="body" :disabled="embedded">
    <Transition name="jx-drawer">
      <div v-if="embedded || open" class="jx-history-root" :class="{ 'is-embedded': embedded }">
        <div v-if="!embedded" class="jx-history-backdrop" @click="emit('close')"></div>
        <aside class="jx-history-panel" role="dialog" aria-modal="true" aria-label="任务记录">
          <div v-if="embedded" class="jx-history-dragbar" aria-hidden="true"></div>
          <header class="jx-history-head">
            <div class="jx-history-heading">
              <span class="jx-history-mark"><svg class="jx-ic"><use href="#i-clock" /></svg></span>
              <div>
                <h2>任务记录</h2>
                <p>本地持久化 · 最近 {{ history.length }} 条 · 当前显示 {{ filteredHistory.length }} 条</p>
              </div>
            </div>
            <button v-if="!embedded" type="button" class="jx-icon-btn" title="关闭任务记录" aria-label="关闭任务记录" @click="emit('close')"><svg class="jx-ic"><use href="#i-x" /></svg></button>
          </header>

          <div class="jx-history-toolbar" aria-label="任务记录工具">
            <div class="jx-history-filters" role="group" aria-label="按模式筛选任务记录">
              <button v-for="f in modeFilters" :key="f.id" type="button" class="jx-history-tool jx-history-filter" :class="{ 'is-active': activeFilter === f.id }" :data-tip="`${f.label} · ${filterCounts[f.id] || 0} 条`" :title="`${f.label} · ${filterCounts[f.id] || 0} 条`" :aria-label="`筛选${f.label}，${filterCounts[f.id] || 0} 条`" :aria-pressed="activeFilter === f.id" @click="activeFilter = f.id">
                <svg class="jx-ic"><use :href="`#i-${f.icon}`" /></svg>
              </button>
            </div>
            <div class="jx-history-actions" role="group" aria-label="批量操作与输出目录">
              <button type="button" class="jx-history-tool jx-history-view" :class="{ 'is-active': viewMode === 'list' }" :data-tip="viewMode === 'grid' ? '切换为列表视图' : '切换为网格视图'" :title="viewMode === 'grid' ? '切换为列表视图' : '切换为网格视图'" :aria-label="viewMode === 'grid' ? '切换为列表视图' : '切换为网格视图'" @click="toggleHistoryView"><svg v-if="viewMode === 'list'" class="jx-ic" viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg><svg v-else class="jx-ic" viewBox="0 0 24 24"><path d="M8 6h13M8 12h13M8 18h13"/><circle cx="3.5" cy="6" r="1"/><circle cx="3.5" cy="12" r="1"/><circle cx="3.5" cy="18" r="1"/></svg></button>
              <button type="button" class="jx-history-tool" :class="{ 'is-active': allFilteredSelected }" :data-tip="allFilteredSelected ? '取消全选当前筛选' : `全选当前筛选 · ${selectableFiltered.length} 条可删`" :title="allFilteredSelected ? '取消全选当前筛选' : '全选当前筛选'" :aria-label="allFilteredSelected ? '取消全选当前筛选' : '全选当前筛选'" :disabled="!selectableFiltered.length || deleting" @click="toggleSelectAll">
                <svg class="jx-ic"><use href="#i-check-square" /></svg>
              </button>
              <button type="button" class="jx-history-tool is-danger" :data-tip="selectedCount ? `删除已选 ${selectedCount} 条记录（保留成片文件）` : '请先勾选要删除的任务记录'" :title="selectedCount ? `删除已选 ${selectedCount} 条记录` : '请先勾选要删除的任务记录'" :aria-label="`删除已选 ${selectedCount} 条记录`" :disabled="!selectedCount || deleting" @click="removeSelected">
                <svg v-if="deleting" class="jx-ic jx-spin-ic"><use href="#i-loader" /></svg><svg v-else class="jx-ic"><use href="#i-trash" /></svg><span v-if="selectedCount" class="jx-history-sel-count">{{ selectedCount }}</span>
              </button>
              <button type="button" class="jx-history-tool" data-tip="打开成片输出目录 · data/outputs" title="打开成片输出目录" aria-label="打开成片输出目录" @click="openOutputs">
                <svg class="jx-ic"><use href="#i-folder" /></svg>
              </button>
            </div>
          </div>

          <div class="jx-history-body" :class="viewMode === 'grid' ? 'is-view-grid' : 'is-view-list'">
            <div v-if="historyLoading && !history.length" class="jx-history-empty">
              <svg class="jx-ic jx-spin-ic"><use href="#i-loader" /></svg><span>正在读取本地任务记录…</span>
            </div>
            <div v-else-if="!history.length" class="jx-history-empty">
              <span class="jx-history-empty-art"><svg class="jx-ic"><use href="#i-film" /></svg></span>
              <b>还没有渲染记录</b>
              <span>点击「生成并加入队列」后，任务会出现在这里</span>
            </div>
            <div v-else-if="!filteredHistory.length" class="jx-history-empty">
              <span class="jx-history-empty-art"><svg class="jx-ic"><use :href="`#i-${modeFilters.find(f => f.id === activeFilter)?.icon || 'stack'}`" /></svg></span>
              <b>「{{ modeFilters.find(f => f.id === activeFilter)?.label }}」暂无任务记录</b>
              <span>切换到其他模式，或点「全部模式」查看全部 {{ history.length }} 条记录</span>
              <button type="button" class="jx-history-reset-filter" @click="activeFilter = 'all'">查看全部模式</button>
            </div>
            <template v-else>
              <button
                v-for="item in filteredHistory" :key="item.id" type="button" class="jx-history-card"
                :data-job-id="item.id" :data-kind="item.kind"
                :class="[`is-${item.status}`, `is-kind-${item.kind}`, { 'is-missing': outputMissing(item), 'is-clickable': canPreview(item) && !rendering, 'is-selected': isSelected(item), 'is-selectable': canSelect(item), 'is-select-disabled': !canSelect(item) }]"
                @click="choose(item)"
              >
                <span class="jx-history-check" :class="{ 'is-checked': isSelected(item), 'is-disabled': !canSelect(item) }" role="checkbox" :aria-checked="isSelected(item)" :aria-disabled="!canSelect(item)" :aria-label="isSelected(item) ? `取消选择 ${jobTitle(item)}` : `选择 ${jobTitle(item)}`" :title="canSelect(item) ? (isSelected(item) ? '取消勾选' : '勾选以批量删除记录') : '运行中的任务暂不可删除'" @click.stop.prevent="toggleSelected(item)">
                  <svg v-if="isSelected(item)" class="jx-ic"><use href="#i-check" /></svg>
                </span>
<span class="jx-history-thumb" aria-hidden="true">
<img v-if="hasThumbnail(item)" class="jx-history-thumb-img" :src="`/api/v1/jobs/${encodeURIComponent(item.id)}/thumb`" loading="lazy" decoding="async" alt=""/>
<svg v-else class="jx-ic"><use :href="jobIcon(item)" /></svg>
<i v-if="hasThumbnail(item) && canPlayVideo(item)" class="jx-history-thumb-play"><svg class="jx-ic"><use href="#i-play"/></svg></i>
</span>
                <span class="jx-history-info">
                  <span class="jx-history-row">
                    <b class="jx-history-name">{{ jobTitle(item) }}</b>
                    <span class="jx-history-state">{{ statusLabel(item) }}</span>
                    <span v-if="item.status==='queued'||item.status==='running'" class="jx-history-queue-cancel" role="button" tabindex="0" :title="item.status==='running'?'停止正在运行的任务':'取消排队任务'" @click.stop.prevent="cancelQueuedTask(item)" @keydown.enter.stop.prevent="cancelQueuedTask(item)">{{ item.status==='running' ? '停止' : '取消' }}</span>
                    <span v-if="['render','template','vocal','audio-tool','scene-split','reframe'].includes(item.kind) && (item.status==='failed'||item.status==='cancelled')" class="jx-history-queue-retry" role="button" tabindex="0" title="按保存的原配置重新加入队列" @click.stop.prevent="retryTask(item)" @keydown.enter.stop.prevent="retryTask(item)">重试</span>
                  </span>
                  <span class="jx-history-meta" :class="{ 'is-error': (item.status === 'failed' && item.error) || outputMissing(item) }">{{ jobMeta(item) }}</span>
                  <span class="jx-history-foot">
                    <span>{{ formatTime(item.created_at) }}</span>
                    <span v-if="jobFoot(item)">{{ jobFoot(item) }}</span>
                  </span>
                </span>
                <svg v-if="canPlayVideo(item)" class="jx-ic jx-history-go"><use href="#i-arrow-right" /></svg>
              </button>
            </template>
          </div>
          <footer class="jx-history-footnote">
            <svg class="jx-ic"><use href="#i-lock" /></svg>
            <span>成片保存在本机 data/outputs；勾选任务可批量删除记录（不会删除已生成的成片文件）</span>
          </footer>
        </aside>
      </div>
    </Transition>
  </Teleport>
  <Teleport to="body">
    <Transition name="jx-drawer">
      <div v-if="previewJob" class="jx-asset-modal-backdrop jx-history-preview-backdrop" @click.self="closeHistoryPreview">
        <section class="jx-asset-modal jx-history-preview-modal" role="dialog" aria-modal="true" :aria-label="`成片预览 ${jobTitle(previewJob)}`">
          <header>
            <div>
              <span class="jx-eyebrow">HISTORY PREVIEW · 历史成片弹窗播放</span>
              <h3>{{ jobTitle(previewJob) }}</h3>
              <p>{{ jobMeta(previewJob) }} · {{ formatTime(previewJob.created_at) }} · {{ statusLabel(previewJob) }}</p>
            </div>
            <button type="button" class="jx-asset-modal-close" title="关闭成片预览" aria-label="关闭成片预览" @click="closeHistoryPreview">×</button>
          </header>
          <div class="jx-asset-modal-stage">
            <video ref="previewVideo" :key="previewJob.id" :src="raw(previewJob)?.video_url" controls autoplay playsinline @enterpictureinpicture="pipActive = true" @leavepictureinpicture="pipActive = false"></video>
          </div>
          <footer>
            <span>正在弹窗播放真实历史成片；支持播放暂停、拖动进度、音量和全屏。关闭后停止播放，历史任务不会被修改。</span>
            <div class="jx-history-preview-actions">
              <button type="button" class="jx-history-mini-player" :class="{ 'is-active': pipActive }" :title="pipActive?'退出小窗口播放':'在悬浮小窗口中继续播放'" @click="toggleMiniPlayer"><svg class="jx-ic"><use href="#i-square"/></svg>{{ pipActive ? '退出小窗' : '小窗口播放' }}</button>
              <button v-if="canPreview(previewJob)" type="button" class="is-primary" @click="openPreviewInEditor">在卡点创作中打开</button>
              <button type="button" @click="closeHistoryPreview">关闭预览</button>
            </div>
          </footer>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>
