<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { jxApi, type ReframeCropKeyframe, type ReframeLayout, type ReframeMeta, type ReframeRequest, type ReframeResult, type ReframeTrackingMode } from '@/api/jxClient'
import { useJxLibrary } from '@/composables/useJxLibrary'
import { useJxQueuedJob } from '@/composables/useJxQueuedJob'
import { useJxJobStore } from '@/stores/useJxJobStore'
import { useJxProjectStore } from '@/stores/useJxProjectStore'
import { useJxCompletion } from '@/composables/useJxCompletion'
import { useJxLibraryDrop } from '@/composables/useJxLibraryDrop'
import { showToast } from '@/composables/useJxToast'
import JxVramMeter from './JxVramMeter.vue'
import JxTaskProgress from './JxTaskProgress.vue'
import JxDirectoryBrowser from './JxDirectoryBrowser.vue'

const emit = defineEmits<{ (event: 'navigate', module: 'beat' | 'scenes', assetId: string): void }>()
const library = useJxLibrary()
const { dropActive, dropUploading, dropEnter, dropLeave, dropFiles } = useJxLibraryDrop(['video'], async assets => { const first=assets[0]; if(first){await chooseVideo(first.id); if(layout.value==='split_screen')splitIds.value=Array.from(new Set([...splitIds.value,...assets.map(a=>a.id)])).slice(0,3); showToast(`已导入我的素材→视频并自动选中：${first.filename}${assets.length>1?`（共${assets.length}个）`:''}`,{success:true})} })
const directoryVideos = ref<any[]>([]); const videoDirOpen = ref(false)
const allVideos = computed(() => { const map=new Map<string,any>(); for(const item of library.videos.value) map.set(item.id,item); for(const item of directoryVideos.value) map.set(item.id,item); return [...map.values()] })
async function onVideoDirectorySelected(payload:any){ directoryVideos.value=(payload.items||[]).filter((x:any)=>x.kind==='video').map((x:any)=>({...x,source:'directory'})); const first=directoryVideos.value[0]; if(first){ await chooseVideo(first.id); showToast(`已从目录读取 ${directoryVideos.value.length} 个视频，仅当前模式可用`,{success:true}) } }
const videoPickerOpen=ref(false); const pickerQuery=ref(''); const pickerOrigin=ref<'all'|'library'|'directory'>('all'); const pickerDraft=ref(''); const pickerSplitDraft=ref<string[]>([])
const pickerVideos=computed(()=>{const dirIds=new Set(directoryVideos.value.map((v:any)=>v.id));const query=pickerQuery.value.trim().toLowerCase();return allVideos.value.filter((v:any)=>{const origin=dirIds.has(v.id)?'directory':'library';if(pickerOrigin.value!=='all'&&origin!==pickerOrigin.value)return false;return !query||String(v.filename).toLowerCase().includes(query)})})
const pickerDraftSingle=computed(()=>allVideos.value.find((v:any)=>v.id===pickerDraft.value)||null)
const pickerDraftSplitVideos=computed(()=>pickerSplitDraft.value.map(id=>allVideos.value.find((v:any)=>v.id===id)).filter(Boolean))
function videoOrigin(id:string){return directoryVideos.value.some((v:any)=>v.id===id)?'目录临时素材':'素材库/视频'}
function openVideoPicker(){if(running.value)return;pickerQuery.value='';pickerOrigin.value='all';pickerDraft.value=selectedId.value||'';pickerSplitDraft.value=[...splitIds.value];videoPickerOpen.value=true}
function closeVideoPicker(){if(!running.value)videoPickerOpen.value=false}
function pickVideoCandidate(v:any){if(layout.value!=='split_screen'){pickerDraft.value=v.id;return}const at=pickerSplitDraft.value.indexOf(v.id);if(at>=0)pickerSplitDraft.value.splice(at,1);else if(pickerSplitDraft.value.length<3)pickerSplitDraft.value.push(v.id);else showToast('三片分屏最多选择3段不同视频')}
function removePickerSplit(id:string){pickerSplitDraft.value=pickerSplitDraft.value.filter(x=>x!==id)}
async function confirmVideoPicker(){if(layout.value==='split_screen'){if(pickerSplitDraft.value.length!==3){showToast(`三片分屏需要选择3段不同视频，当前 ${pickerSplitDraft.value.length} 段`);return}splitIds.value=[...pickerSplitDraft.value];videoPickerOpen.value=false;showToast('已确认3段分屏视频，顺序按①②③显示',{success:true});return}if(!pickerDraft.value){showToast('请先选择一个源视频');return}const changed=pickerDraft.value!==selectedId.value;videoPickerOpen.value=false;if(changed){await chooseVideo(pickerDraft.value);showToast('已更换源视频并重新初始化取景设置',{success:true})}}
function pickerUpload(){videoPickerOpen.value=false;pickVideos()}
function pickerPickDirectory(){videoPickerOpen.value=false;videoDirOpen.value=true}
function removeSummarySplit(id:string){if(running.value)return;splitIds.value=splitIds.value.filter(x=>x!==id)}
const jobStore = useJxJobStore()
const projectStore = useJxProjectStore()
const completion = useJxCompletion()
const { job, result, error, running, progress, cancelRequested, attach, detach, cancel } = useJxQueuedJob<ReframeResult>()
const uploadInput = ref<HTMLInputElement | null>(null)
const frameRef = ref<HTMLElement | null>(null)
const previewEls = ref<(HTMLVideoElement | null)[]>([])
const selectedId = ref('')
const meta = ref<ReframeMeta | null>(null)
const metaLoading = ref(false)
const metaError = ref('')
const uploading = ref(false)
const previewPlaying = ref(false)
const previewTime = ref(0)

const presets = [
  { id: 'portrait', label: '竖屏 9:16', width: 1080, height: 1920 },
  { id: 'landscape', label: '横屏 16:9', width: 1920, height: 1080 },
  { id: 'square', label: '方形 1:1', width: 1080, height: 1080 },
  { id: 'four_five', label: '竖图 4:5', width: 1080, height: 1350 },
  { id: 'three_four', label: '竖图 3:4', width: 1080, height: 1440 },
  { id: 'ultrawide', label: '宽银幕 21:9', width: 2560, height: 1080 },
  { id: 'custom', label: '自定义', width: 0, height: 0 },
]
const layouts: { id: ReframeLayout; label: string; tag: string; desc: string; icon: string }[] = [
  { id: 'blur', label: '模糊背景', tag: '柔边延展', desc: '保留完整前景，两侧或上下留白用同源模糊背景铺满', icon: 'sparkles' },
  { id: 'pad_black', label: '纯黑留边', tag: '完整稳定', desc: '不裁切不拉伸，空白处用纯黑或自定义颜色填充', icon: 'square' },
  { id: 'triptych', label: '三联同步', tag: '参考片同款', desc: '同一帧同步重复三份：竖转横排三列，横转竖排三行', icon: 'film' },
  { id: 'crop_fill', label: '框选裁切', tag: '精准特写', desc: '按目标比例手动框选源画面区域，放大铺满无背景留边', icon: 'crop' },
  { id: 'split_screen', label: '三片分屏', tag: '三个不同视频', desc: '选择3段不同视频，同时填入三列或三行分屏，统一解码后一次合成', icon: 'stack' },
]
const targetPreset = ref('landscape')
const customW = ref(1920)
const customH = ref(1080)
const layout = ref<ReframeLayout>('blur')
const backgroundColor = ref('#000000')
const blurSigma = ref(40)
const bgDim = ref(15)
const bgSat = ref(110)
const triGap = ref(0)
const trackingMode = ref<ReframeTrackingMode>('static')
const trackingKeyframes = ref<ReframeCropKeyframe[]>([])
const splitIds = ref<string[]>([])
const crop = reactive({ x: 0, y: 0, w: 600, h: 1080 })
const colorPresets = ['#000000', '#07080C', '#111827', '#FFFFFF']

const chosenVideo = computed(() => allVideos.value.find(v => v.id === selectedId.value) || null)
const sourceUrl = computed(() => selectedId.value ? `/api/v1/assets/${encodeURIComponent(selectedId.value)}/video?v=${chosenVideo.value?.size || 0}` : '')
function assetUrl(id: string) { const v = allVideos.value.find(item => item.id === id); return `/api/v1/assets/${encodeURIComponent(id)}/video?v=${v?.size || 0}` }
const targetW = computed(() => targetPreset.value === 'custom' ? Math.max(64, Math.min(3840, Math.round(customW.value / 2) * 2)) : presets.find(p => p.id === targetPreset.value)!.width)
const targetH = computed(() => targetPreset.value === 'custom' ? Math.max(64, Math.min(3840, Math.round(customH.value / 2) * 2)) : presets.find(p => p.id === targetPreset.value)!.height)
const targetRatio = computed(() => targetW.value / targetH.value)
const activeLayout = computed(() => layouts.find(l => l.id === layout.value) || layouts[0])
const previewCount = computed(() => layout.value === 'blur' ? 2 : layout.value === 'triptych' ? 3 : 1)
const canvasHeight = computed(() => targetRatio.value > 2.15 ? 480 : 565)
const cropBoxStyle = computed(() => meta.value ? { left: `${crop.x / meta.value.width * 100}%`, top: `${crop.y / meta.value.height * 100}%`, width: `${crop.w / meta.value.width * 100}%`, height: `${crop.h / meta.value.height * 100}%` } : {})
const blurBgStyle = computed(() => ({ filter: `blur(${Math.min(55, blurSigma.value * 0.72)}px) brightness(${Math.max(0.3, 1 - bgDim.value / 100)}) saturate(${bgSat.value / 100})`, transform: 'scale(1.14)' }))
const triGeometry = computed(() => {
  const m = meta.value
  if (!m) return { columns: true, widths: [640, 640, 640], heights: [1080, 1080, 1080], positions: [[0, 0], [640, 0], [1280, 0]] }
  const tw = targetW.value, th = targetH.value, srcAspect = m.width / m.height, targetAspect = tw / th
  const columns = targetAspect > srcAspect
  // Same cover-cell geometry as the FFmpeg service: gap 0 fills every pixel seamlessly.
  const gap = Math.max(0, Math.min(triGap.value, Math.floor(Math.min(tw, th) / 10)))
  if (columns) {
    const base = Math.max(2, Math.floor((tw - 2 * gap) / 3))
    const widths = [base, base, Math.max(2, tw - 2 * (base + gap))]
    return { columns, widths, heights: [th, th, th], positions: [0, 1, 2].map(i => [i * (base + gap), 0]) }
  }
  const base = Math.max(2, Math.floor((th - 2 * gap) / 3))
  const heights = [base, base, Math.max(2, th - 2 * (base + gap))]
  return { columns, widths: [tw, tw, tw], heights, positions: [0, 1, 2].map(i => [0, i * (base + gap)]) }
})

const splitGeometry = computed(() => {
  const tw = targetW.value, th = targetH.value, columns = tw / th >= 1
  const gap = Math.max(0, Math.min(triGap.value, Math.floor(Math.min(tw, th) / 10)))
  if (columns) {
    const base = Math.max(2, Math.floor((tw - 2 * gap) / 3)), widths = [base, base, Math.max(2, tw - 2 * (base + gap))]
    return { widths, heights: [th, th, th], positions: [0, 1, 2].map(i => [i * (base + gap), 0]) }
  }
  const base = Math.max(2, Math.floor((th - 2 * gap) / 3)), heights = [base, base, Math.max(2, th - 2 * (base + gap))]
  return { widths: [tw, tw, tw], heights, positions: [0, 1, 2].map(i => [0, i * (base + gap)]) }
})

const statusText = computed(() => running.value ? `${job.value?.stage || '正在重构'} · ${Math.round(progress.value)}%` : result.value ? `重构完成 · ${result.value.layout_label} · ${result.value.width}×${result.value.height}` : meta.value ? '就绪 · 可开始重构' : '就绪 · 请选择视频')

function fmtDuration(seconds: number) { return `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(Math.floor(seconds % 60)).padStart(2, '0')}` }
function fmtSize(bytes: number) { return bytes > 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB` }
function resetCrop() {
  const m = meta.value
  if (!m) return
  const sa = m.width / m.height, ta = targetRatio.value
  if (sa > ta) Object.assign(crop, { x: Math.round((m.width - m.height * ta) / 2), y: 0, w: Math.round(m.height * ta), h: m.height })
  else Object.assign(crop, { x: 0, y: Math.round((m.height - m.width / ta) / 2), w: m.width, h: Math.round(m.width / ta) })
}
function cropPosition(where: 'left' | 'center' | 'right') {
  if (!meta.value) return
  crop.x = where === 'left' ? 0 : where === 'right' ? meta.value.width - crop.w : Math.round((meta.value.width - crop.w) / 2)
}
function stopPreview() {
  previewPlaying.value = false; previewTime.value = 0
  for (const el of previewEls.value) { if (el) { el.pause(); el.currentTime = 0 } }
}
function bindPreview(el: any, index: number) { previewEls.value[index] = el as HTMLVideoElement | null }
async function togglePreview() {
  const els = previewEls.value.filter((v): v is HTMLVideoElement => Boolean(v))
  if (!els.length) return
  if (previewPlaying.value) { els.forEach(v => v.pause()); previewPlaying.value = false; return }
  try { await Promise.all(els.map(v => v.play())); previewPlaying.value = true } catch { showToast('预览暂时无法播放，可直接导出成片'); previewPlaying.value = false }
}
function seekPreview(event: Event) {
  const target = Number((event.target as HTMLInputElement).value)
  previewTime.value = target
  previewEls.value.forEach(v => { if (v) v.currentTime = target })
}
function onPreviewTick() {
  const primary = previewEls.value[0]
  if (!primary) return
  previewTime.value = primary.currentTime
  for (let i = 1; i < previewEls.value.length; i++) {
    const follower = previewEls.value[i]
    if (follower && Math.abs(follower.currentTime - primary.currentTime) > 0.06) follower.currentTime = primary.currentTime
  }
}
function selectLayout(id: ReframeLayout) {
  if (running.value) return
  if (id === 'split_screen' && !splitIds.value.length) splitIds.value = selectedId.value ? [selectedId.value] : []
  layout.value = id
}
function onVideoRow(id: string) {
  if (layout.value === 'split_screen') {
    if (id === splitIds.value[0]) return
    const at = splitIds.value.indexOf(id)
    if (at >= 0) splitIds.value.splice(at, 1)
    else if (splitIds.value.length < 3) splitIds.value.push(id)
    else showToast('三片分屏最多选择3段不同视频')
    return
  }
  chooseVideo(id)
}
function addTrackingKeyframe() {
  if (!meta.value || running.value) return
  const point: ReframeCropKeyframe = { t: Number(previewTime.value.toFixed(2)), x: Number((crop.x / meta.value.width).toFixed(6)), y: Number((crop.y / meta.value.height).toFixed(6)), width: Number((crop.w / meta.value.width).toFixed(6)), height: Number((crop.h / meta.value.height).toFixed(6)) }
  const rest = trackingKeyframes.value.filter(k => Math.abs(k.t - point.t) > 0.03)
  trackingKeyframes.value = [...rest, point].sort((a, b) => a.t - b.t)
  showToast(`已记录 ${point.t.toFixed(2)}s 的取景关键帧 · 共 ${trackingKeyframes.value.length} 个`, { success: true })
}
function removeTrackingKeyframe(t: number) { trackingKeyframes.value = trackingKeyframes.value.filter(k => k.t !== t) }
async function chooseVideo(id: string) {
  if (running.value) return
  selectedId.value = id; metaLoading.value = true; metaError.value = ''; detach(); result.value = null; error.value = ''
  stopPreview(); previewEls.value = []
  try {
    const m = await jxApi.reframeMeta(id)
    meta.value = m
    targetPreset.value = m.width > m.height ? 'portrait' : 'landscape'
    trackingKeyframes.value = []; trackingMode.value = 'static'
    await nextTick(); resetCrop()
  } catch (exc) { meta.value = null; metaError.value = exc instanceof Error ? exc.message : String(exc) }
  finally { metaLoading.value = false; await nextTick(); const panel = document.querySelector('.rf-panel'); if (panel) panel.scrollTop = 0 }
}
function pickVideos() { if (!running.value && !uploading.value) uploadInput.value?.click() }
async function onUpload(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? []); input.value = ''
  if (!files.length) return
  uploading.value = true
  try { const count = await library.uploadVideos(files); if (count) { showToast(`已导入 ${count} 个视频`, { success: true }); await chooseVideo(library.videos.value[0].id) } else showToast('选中的文件里没有可用视频') }
  catch (exc) { showToast(exc instanceof Error ? exc.message : String(exc), { duration: 5000 }) }
  finally { uploading.value = false }
}

// Crop editor pointer handling: move the whole frame or resize from any corner with target aspect locked.
let drag: { mode: 'move' | 'resize'; handle: string; cx: number; cy: number; box: { x: number; y: number; w: number; h: number }; sx: number; sy: number } | null = null
function startMove(event: PointerEvent) {
  if (!meta.value || running.value || !frameRef.value) return
  event.preventDefault()
  const rect = frameRef.value.getBoundingClientRect()
  drag = { mode: 'move', handle: '', cx: event.clientX, cy: event.clientY, box: { ...crop }, sx: meta.value.width / rect.width, sy: meta.value.height / rect.height }
  window.addEventListener('pointermove', onDrag); window.addEventListener('pointerup', endDrag); window.addEventListener('pointercancel', endDrag)
}
function startResize(event: PointerEvent, handle: string) {
  if (!meta.value || running.value || !frameRef.value) return
  event.preventDefault(); event.stopPropagation()
  const rect = frameRef.value.getBoundingClientRect()
  drag = { mode: 'resize', handle, cx: event.clientX, cy: event.clientY, box: { ...crop }, sx: meta.value.width / rect.width, sy: meta.value.height / rect.height }
  window.addEventListener('pointermove', onDrag); window.addEventListener('pointerup', endDrag); window.addEventListener('pointercancel', endDrag)
}
function onDrag(event: PointerEvent) {
  if (!drag || !meta.value) return
  const dx = (event.clientX - drag.cx) * drag.sx, dy = (event.clientY - drag.cy) * drag.sy, start = drag.box, m = meta.value
  if (drag.mode === 'move') {
    crop.x = Math.round(Math.max(0, Math.min(m.width - crop.w, start.x + dx)))
    crop.y = Math.round(Math.max(0, Math.min(m.height - crop.h, start.y + dy)))
    return
  }
  const east = drag.handle.includes('e'), south = drag.handle.includes('s'), aspect = targetRatio.value
  const horizontalW = start.w + (east ? dx : -dx), verticalW = (start.h + (south ? dy : -dy)) * aspect
  const byX = Math.abs(dx) > Math.abs(dy * aspect)
  const minW = Math.max(64, m.width * 0.08)
  const spaceX = east ? m.width - start.x : start.x + start.w
  const spaceH = south ? m.height - start.y : start.y + start.h
  const maxW = Math.min(spaceX, spaceH * aspect)
  const nw = Math.max(Math.min(minW, maxW), Math.min(maxW, byX ? horizontalW : verticalW))
  const nh = nw / aspect
  crop.w = Math.round(nw); crop.h = Math.round(nh)
  crop.x = Math.round(east ? start.x : start.x + start.w - nw)
  crop.y = Math.round(south ? start.y : start.y + start.h - nh)
}
function endDrag() { drag = null; window.removeEventListener('pointermove', onDrag); window.removeEventListener('pointerup', endDrag); window.removeEventListener('pointercancel', endDrag) }
function setNumber(key: 'blurSigma' | 'bgDim' | 'bgSat' | 'triGap', event: Event) {
  const ranges = { blurSigma: [4, 100], bgDim: [0, 70], bgSat: [0, 180], triGap: [0, 260] } as const
  const value = Number((event.target as HTMLInputElement).value)
  if (!Number.isFinite(value)) return
  ;( { blurSigma, bgDim, bgSat, triGap } )[key].value = Math.max(ranges[key][0], Math.min(ranges[key][1], Math.round(value)))
}
function buildPayload(): ReframeRequest {
  const payload: ReframeRequest = {
    video_id: selectedId.value, target_width: targetW.value, target_height: targetH.value, layout: layout.value,
    background_color: backgroundColor.value, blur_sigma: blurSigma.value, background_dim: bgDim.value, background_saturation: bgSat.value, triptych_gap: triGap.value,
  }
  if (layout.value === 'crop_fill' && meta.value) {
    payload.crop_x = crop.x / meta.value.width; payload.crop_y = crop.y / meta.value.height
    payload.crop_width = crop.w / meta.value.width; payload.crop_height = crop.h / meta.value.height
    payload.tracking_mode = trackingMode.value
    payload.crop_keyframes = trackingMode.value === 'keyframes' ? trackingKeyframes.value : []
  }
  if (layout.value === 'split_screen') {
    payload.video_id = splitIds.value[0] || selectedId.value
    payload.video_ids = splitIds.value.slice(1)
  }
  return payload
}
async function start() {
  if (!meta.value || !selectedId.value) { showToast('请先选择或上传一个源视频'); return }
  if (layout.value === 'split_screen' && splitIds.value.length !== 3) { showToast('三片分屏需要选择3段不同的视频（当前 ' + splitIds.value.length + ' 段）'); return }
  if (layout.value === 'crop_fill' && trackingMode.value === 'keyframes' && trackingKeyframes.value.length < 2) { showToast('运动关键帧至少需要记录2个不同时刻的取景框'); return }
  stopPreview(); const payload={...buildPayload(),batch_id:`ref_${Date.now().toString(36)}`,batch_name:`画幅重构 · ${activeLayout.value.label}`,batch_index:1,task_title:`画幅重构 · ${activeLayout.value.label} · ${meta.value.filename}`}; const queued=await jobStore.enqueueApiJob(()=>jxApi.processReframe(payload),payload.task_title); attach(queued)
}
function handoff(module: 'beat' | 'scenes') { if (result.value) emit('navigate', module, result.value.asset_id) }
function resultFxTitle(r: ReframeResult): string {
  if (r.layout === 'split_screen') return r.split_axis === 'rows' ? '三片分行' : '三片分列'
  if (r.triptych_axis) return r.triptych_axis === 'columns' ? '三列同步' : '三行同步'
  if (r.tracking_mode === 'auto') return `自动跟随 · ${r.tracking_samples || 0}采样`
  if (r.tracking_mode === 'keyframes') return `运动取景 · ${r.tracking_samples || 0}关键帧`
  if (r.crop_pixels) return '锁定框选区域'
  if (r.layout === 'blur') return `Sigma ${r.blur_sigma}`
  return '原始比例适配'
}
function resultFxDetail(r: ReframeResult): string {
  if (r.layout === 'split_screen') return `${(r.split_videos || []).join(' / ')} · ${r.split_duration?.toFixed(2)}s`
  if (r.triptych_axis) return `${r.copy_width}×${r.copy_height} · 间隔 ${r.gap}px`
  if (r.crop_pixels && r.tracking_path?.length) return `${r.tracking_path.length}个位置点 · 框 ${r.crop_pixels.width}×${r.crop_pixels.height}`
  if (r.crop_pixels) return `X${r.crop_pixels.x} Y${r.crop_pixels.y} · ${r.crop_pixels.width}×${r.crop_pixels.height}`
  return '已真实烧录进成片'
}

watch([layout, targetPreset, customW, customH], async () => { stopPreview(); previewEls.value = []; await nextTick(); resetCrop() })
watch([targetPreset, customW, customH], () => { trackingKeyframes.value = [] })
watch(blurSigma, () => undefined)
onMounted(async () => {
  try { await library.refresh(); if (library.videos.value.length) await chooseVideo(library.videos.value[0].id); const bundle=projectStore.takeLibraryAssets('reframe'); if(bundle){const vid=bundle.mediaIds.find(id=>library.videos.value.some(v=>v.id===id));if(vid)await chooseVideo(vid)} }
  catch (exc) { showToast(exc instanceof Error ? exc.message : String(exc)) }
})
onBeforeUnmount(() => { stopPreview(); endDrag() })
</script>

<template>
<main class="jx-module jx-reframe ref-workspace" @dragenter.prevent="dropEnter" @dragleave.prevent="dropLeave" @dragover.prevent @drop.prevent="dropFiles"><Teleport to="body"><div v-if="dropActive" class="jx-drop-mask jx-mode-drop-mask"><div><svg class="jx-ic"><use href="#i-upload"/></svg><b>{{ dropUploading?'正在导入我的素材…':'松开放入视频，自动设为当前源' }}</b><small>文件进入我的素材→视频；三片分屏时可一次拖入最多3个视频自动填充</small></div></div></Teleport>
    <header class="jx-module-head">
      <div><span class="jx-eyebrow">REFRAME STUDIO · CANVAS RESHAPE & CROP</span><h2><span class="jx-module-icon is-blue"><svg class="jx-ic"><use href="#i-crop" /></svg></span>画幅重构</h2><p>竖屏横屏互转、模糊或纯黑填充、三联同步重复，也可以手动框选横屏区域裁成任意目标比例。</p></div>
      <span class="jx-tech-badge"><span class="jx-live-dot"></span>FFmpeg Canvas · 原声保留 · 真实MP4导出</span>
      <div class="ref-module-context"><span class="ref-tool-chip"><span>目标画幅</span><b>{{ targetW }}×{{ targetH }}</b></span><span class="ref-tool-chip"><span>适配方式</span><b>{{ activeLayout.label }}</b></span></div>
    </header>
    <div class="rf-body">
      <Teleport to="#ref035Rail"><aside class="jx-tool-panel rf-panel">
        <input ref="uploadInput" type="file" accept=".mp4,.mov,.mkv,.webm,.avi,.m4v,video/*" hidden @change="onUpload" />
        <section class="jx-tool-block rf-source-block">
          <div class="jx-tool-block-head"><span class="jx-tool-step">01</span><div><h3>{{ layout === 'split_screen' ? '分屏视频' : '源视频' }} <small>{{ layout === 'split_screen' ? `${splitIds.length} / 3 已选` : chosenVideo ? fmtSize(chosenVideo.size) : '未选择' }}</small></h3><p>{{ layout === 'split_screen' ? '从弹窗中选择3段不同视频，顺序即三格顺序' : '当前素材确认后再切换，避免误触重置取景设置' }}</p></div></div>
          <template v-if="layout !== 'split_screen'"><div v-if="chosenVideo" class="rf-current-source"><div class="rf-current-cover"><img :src="`/api/v1/assets/${encodeURIComponent(chosenVideo.id)}/thumb`" :alt="chosenVideo.filename"/><span>当前源</span></div><div class="rf-current-info"><b :title="chosenVideo.filename">{{chosenVideo.filename}}</b><small>{{fmtSize(chosenVideo.size)}} · {{meta?`${meta.width}×${meta.height} · ${Number(meta.duration).toFixed(1)}秒`:'读取属性中…'}}</small><em>{{videoOrigin(chosenVideo.id)}}</em></div></div><div v-else class="rf-current-empty"><svg class="jx-ic"><use href="#i-film"/></svg><div><b>还没有选择源视频</b><small>从我的素材或本地目录选择一个视频</small></div></div><button type="button" class="rf-open-picker-btn" :disabled="running||uploading" @click="openVideoPicker"><svg class="jx-ic"><use href="#i-film"/></svg>{{chosenVideo?'更换视频':'选择源视频'}}<small>打开大选择器</small></button></template>
          <template v-else><div class="rf-split-summary"><div v-for="(id,i) in splitIds" :key="id" class="rf-split-current"><span class="rf-split-no">{{i+1}}</span><div class="rf-split-thumb"><img :src="`/api/v1/assets/${encodeURIComponent(id)}/thumb`" alt=""/></div><div><b :title="allVideos.find(v=>v.id===id)?.filename">{{allVideos.find(v=>v.id===id)?.filename||id}}</b><small>第{{i+1}}格 · {{videoOrigin(id)}}</small></div><button type="button" title="移除这一格" aria-label="移除这一格" :disabled="running" @click="removeSummarySplit(id)">×</button></div><div v-for="n in Math.max(0,3-splitIds.length)" :key="`wait-${n}`" class="rf-split-current is-waiting"><span class="rf-split-no">+</span><div><b>等待选择第{{splitIds.length+n}}段视频</b><small>打开选择器后最多点选3段</small></div></div></div><button type="button" class="rf-open-picker-btn" :disabled="running||uploading" @click="openVideoPicker"><svg class="jx-ic"><use href="#i-stack"/></svg>{{splitIds.length?'更换分屏视频':'选择分屏视频'}}<small>{{splitIds.length}} / 3 已确认</small></button></template>
        </section>
        <section class="jx-tool-block">
          <div class="jx-tool-block-head"><span class="jx-tool-step">02</span><div><h3>目标画幅</h3><p>选择常用比例或输入自定义分辨率</p></div></div>
          <div class="rf-preset-grid"><button v-for="p in presets" :key="p.id" type="button" class="rf-preset-btn" :class="{ 'is-active': targetPreset === p.id }" :disabled="running" @click="targetPreset = p.id"><b>{{ p.label }}</b><small>{{ p.id === 'custom' ? '宽 × 高' : `${p.width}×${p.height}` }}</small></button></div>
          <div v-if="targetPreset === 'custom'" class="rf-custom-size"><label>宽<input v-model.number="customW" type="number" min="64" max="3840" step="2" :disabled="running"></label><span>×</span><label>高<input v-model.number="customH" type="number" min="64" max="3840" step="2" :disabled="running"></label><small>自动取偶数，范围64–3840</small></div>
        </section>
        <section class="jx-tool-block">
          <div class="jx-tool-block-head"><span class="jx-tool-step">03</span><div><h3>适配方式</h3><p>{{ activeLayout.desc }}</p></div></div>
          <div class="rf-layout-grid"><button v-for="item in layouts" :key="item.id" type="button" class="rf-layout-btn" :class="{ 'is-active': layout === item.id }" :disabled="running" @click="selectLayout(item.id)"><svg class="jx-ic"><use :href="`#i-${item.icon}`" /></svg><span><b>{{ item.label }}</b><small>{{ item.tag }}</small></span></button></div>
          <div v-if="layout !== 'crop_fill'" class="rf-layout-params" data-guide="reframe-layout-params">
        <div v-if="layout === 'blur'" class="rf-tuning">
            <label><span>模糊强度 <b>{{ blurSigma }}</b></span><input class="jx-range" type="range" min="4" max="100" :value="blurSigma" :disabled="running" @input="setNumber('blurSigma', $event)"></label>
            <label><span>背景压暗 <b>{{ bgDim }}%</b></span><input class="jx-range" type="range" min="0" max="70" :value="bgDim" :disabled="running" @input="setNumber('bgDim', $event)"></label>
            <label><span>背景饱和 <b>{{ bgSat }}%</b></span><input class="jx-range" type="range" min="0" max="180" :value="bgSat" :disabled="running" @input="setNumber('bgSat', $event)"></label>
          </div>
          <div v-if="layout === 'pad_black' || layout === 'triptych'" class="rf-color-row"><span>{{ layout === 'triptych' ? '三联底色' : '留边颜色' }}</span><button v-for="c in colorPresets" :key="c" type="button" class="rf-color-dot" :class="{ 'is-active': backgroundColor.toUpperCase() === c }" :style="{ background: c }" :title="c" :disabled="running" @click="backgroundColor = c"></button><input type="color" :value="backgroundColor" :disabled="running" aria-label="自定义背景颜色" @input="backgroundColor = ($event.target as HTMLInputElement).value"></div>
          <div v-if="layout === 'triptych' || layout === 'split_screen'" class="rf-tuning one"><label><span>{{ layout === 'split_screen' ? '分屏间隔' : '三联间隔' }} <b>{{ triGap === 0 ? '0 px · 无缝' : `${triGap} px` }}</b></span><input class="jx-range" type="range" min="0" max="120" :value="triGap" :disabled="running" @input="setNumber('triGap', $event)"></label><small>{{ layout === 'split_screen' ? '三片分屏：三格各自cover裁切，保留各自原速并统一帧率；输出时长取三段最短，声音只取第1段。' : '间隔0为无缝满幅：三份各自居中裁边铺满画格，不拉伸；调大才出现分隔。竖转横排三列，横转竖排三行。' }}</small></div>
        </div>
        </section>
        <section v-if="layout === 'crop_fill' && meta" class="jx-tool-block rf-crop-panel" data-guide="reframe-layout-params">
          <div class="jx-tool-block-head"><span class="jx-tool-step">04</span><div><h3>框选裁剪区域</h3><p>拖动框移动，拖四角缩放；比例锁定 {{ targetW }}:{{ targetH }}</p></div></div>
          <div class="rf-crop-actions"><button type="button" :disabled="running" @click="cropPosition('left')">靠左</button><button type="button" :disabled="running" @click="cropPosition('center')">居中</button><button type="button" :disabled="running" @click="cropPosition('right')">靠右</button><button type="button" :disabled="running" @click="resetCrop">重置</button></div>
          <div class="rf-track-tabs" role="group" aria-label="裁剪取景方式"><button v-for="t in ([{id:'static',label:'静态框'},{id:'keyframes',label:'运动关键帧'},{id:'auto',label:'自动人体跟随'}] as const)" :key="t.id" type="button" :class="{ 'is-active': trackingMode === t.id }" :disabled="running" @click="trackingMode = t.id">{{ t.label }}</button></div>
          <div v-if="trackingMode === 'keyframes'" class="rf-keyframes"><div><button type="button" :disabled="running" @click="addTrackingKeyframe">＋记录 {{ previewTime.toFixed(2) }}s 当前取景</button><button v-if="trackingKeyframes.length" type="button" :disabled="running" @click="trackingKeyframes = []">清空</button></div><div v-if="trackingKeyframes.length" class="rf-keyframe-list"><span v-for="k in trackingKeyframes" :key="k.t"><b>{{ k.t.toFixed(2) }}s</b><small>X{{ Math.round(k.x * 100) }}% Y{{ Math.round(k.y * 100) }}%</small><button type="button" aria-label="删除关键帧" @click="removeTrackingKeyframe(k.t)">×</button></span></div><p v-else>播放或拖动到目标时刻，调整框后记录；至少2个关键帧，渲染时按时间线性移动并自动补首尾。</p><small>尺寸以第一个关键帧为准，后续关键帧按框中心插值。</small></div>
          <p v-else-if="trackingMode === 'auto'" class="rf-track-note">导出时逐段检测人脸，必要时回退HOG人体与运动显著性，指数平滑后自动移动取景框；保持固定目标比例，尺寸以初始化裁切为准。</p>
          <div class="rf-crop-metrics"><span>X <b>{{ Math.round(crop.x) }}</b></span><span>Y <b>{{ Math.round(crop.y) }}</b></span><span>宽 <b>{{ Math.round(crop.w) }}</b></span><span>高 <b>{{ Math.round(crop.h) }}</b></span></div>
        </section>
        <div class="jx-tool-note"><svg class="jx-ic"><use href="#i-crop" /></svg><div><b>只转换画幅，不改变节奏</b><span>保留原音频，无卡点/无人声分离；输出登记为可复用视频，可继续送入卡点创作或镜头分割。</span></div></div>
        <button type="button" class="jx-module-primary" data-guide="reframe-start" :disabled="running || !meta || metaLoading" @click="start"><svg v-if="!running" class="jx-ic"><use href="#i-crop" /></svg><svg v-else class="jx-ic jx-spin-ic"><use href="#i-loader" /></svg>{{ running ? `正在重构 · ${Math.round(progress)}%` : '开始重构并加入队列' }}</button>
        <button v-if="running" type="button" class="jx-cancel-wide" :disabled="cancelRequested" @click="cancel">{{ cancelRequested ? '正在取消…' : '取消任务' }}</button>
        <p v-if="error" class="jx-error-box"><svg class="jx-ic"><use href="#i-info" /></svg>{{ error }}</p>
      </aside></Teleport>

      <section class="rf-stage">
        <div v-if="running" class="rf-progress" role="status"><div class="rf-progress-orb"><svg class="jx-ic jx-spin-ic"><use href="#i-crop" /></svg></div><span class="jx-eyebrow">REFRAME ENGINE · REAL FFmpeg RENDER</span><h3>{{ job?.stage || '正在重构画幅' }}</h3><p>{{ job?.message }}</p><div class="rf-progress-bar"><i :style="{ width: `${Math.max(4, progress)}%` }"></i></div><b>{{ Math.round(progress) }}%</b></div>
        <div v-else-if="result" class="rf-result">
          <div class="rf-result-stage"><div class="rf-result-canvas" :style="{ aspectRatio: `${result.width} / ${result.height}`, height: result.width / result.height >= 1.5 ? '435px' : '500px' }"><video :src="result.video_url" controls autoplay playsinline preload="auto"></video></div></div>
          <div class="rf-result-info"><div><span class="jx-eyebrow">REFRAME COMPLETE · REAL H.264 / AAC</span><h3>{{ result.layout_label }} · {{ result.width }}×{{ result.height }}</h3><p>{{ result.filename }} · {{ result.duration.toFixed(2) }} 秒 · {{ result.fps.toFixed(2) }} FPS · {{ fmtSize(result.size_bytes) }} · 实际导出 {{ result.elapsed_seconds.toFixed(1) }} 秒</p></div><a class="rf-download" :href="result.video_url" :download="result.filename"><svg class="jx-ic"><use href="#i-download" /></svg>下载成片</a></div>
          <div class="rf-result-meta"><div><span>源视频</span><b>{{ result.source_width }}×{{ result.source_height }}</b><small>{{ result.source_filename }}</small></div><div><span>目标成片</span><b>{{ result.width }}×{{ result.height }}</b><small>{{ result.layout_label }}</small></div><div><span>音频</span><b>保留原声</b><small>{{ result.audio_codec || 'video only' }}</small></div><div><span>视觉细节</span><b>{{ resultFxTitle(result) }}</b><small>{{ resultFxDetail(result) }}</small></div></div>
          <div class="rf-handoff"><div><b>成片已登记为可复用素材</b><small>保留原音频，可以直接送去其他模式继续创作</small></div><button type="button" @click="handoff('beat')"><svg class="jx-ic"><use href="#i-sparkles" /></svg>送去卡点创作</button><button type="button" @click="handoff('scenes')"><svg class="jx-ic"><use href="#i-scissors" /></svg>送去镜头分割</button></div>
        </div>
        <div v-else-if="metaLoading" class="rf-empty"><div class="rf-loading-ring"></div><h3>正在读取源视频信息…</h3><p>检测真实分辨率、帧率、旋转方向与音轨。</p></div>
        <div v-else-if="metaError" class="rf-empty"><span class="jx-eyebrow">VIDEO METADATA UNAVAILABLE</span><h3>无法读取这个视频</h3><p>{{ metaError }}</p></div>
        <div v-else-if="!meta" class="rf-empty"><div class="rf-empty-art"><span></span><span></span><span></span></div><span class="jx-eyebrow">REFRAME STUDIO · ANY CANVAS, SAME MOMENT</span><h3>一个视频，适配每一种画幅</h3><p>左侧选择源视频，选好目标比例与适配方式，再点击「开始重构并加入队列」。<br>右侧实时预览构图；完成后得到真实H.264/AAC成片。</p><div class="rf-empty-steps"><span><i>1</i>选择源视频</span><b>→</b><span><i>2</i>设定画幅与填充</span><b>→</b><span><i>3</i>开始重构并加入队列</span></div></div>
        <div v-else class="rf-preview">
          <div class="rf-preview-head"><div><b>{{ meta.filename }}</b><small>{{ meta.width }}×{{ meta.height }} · {{ meta.duration.toFixed(2) }} 秒 · {{ meta.fps.toFixed(3) }} FPS · {{ meta.video_codec?.toUpperCase() }} / {{ meta.audio_codec?.toUpperCase() || '无音轨' }}</small></div><span class="rf-preview-tag">{{ activeLayout.label }} · 目标 {{ targetW }}×{{ targetH }}</span></div>
          <div class="rf-preview-area">
            <div v-if="layout === 'crop_fill'" ref="frameRef" class="rf-editor-frame" :style="{ aspectRatio: `${meta.width} / ${meta.height}`, height: meta.width / meta.height > 2 ? '490px' : '570px' }">
              <video :ref="el => bindPreview(el, 0)" :src="sourceUrl" muted playsinline preload="auto" class="rf-editor-video" @timeupdate="onPreviewTick"></video>
              <div class="rf-crop-box" :style="cropBoxStyle" @pointerdown="startMove"><span v-for="h in ['nw','ne','sw','se']" :key="h" class="rf-crop-handle" :class="`is-${h}`" @pointerdown="startResize($event, h)"></span></div>
            </div>
            <div v-else class="rf-live-canvas" :style="{ aspectRatio: `${targetW} / ${targetH}`, height: `${canvasHeight}px`, background: backgroundColor }">
              <template v-if="layout === 'split_screen'"><video v-for="(id, i) in splitIds" :key="id" :ref="el => bindPreview(el, i)" :src="assetUrl(id)" muted playsinline preload="auto" class="rf-live-video rf-triptych-copy" :style="{ left: `${splitGeometry.positions[i][0] / targetW * 100}%`, top: `${splitGeometry.positions[i][1] / targetH * 100}%`, width: `${splitGeometry.widths[i] / targetW * 100}%`, height: `${splitGeometry.heights[i] / targetH * 100}%` }" @timeupdate="i === 0 && onPreviewTick()"></video><div v-for="n in 3 - splitIds.length" :key="`empty-${n}`" class="rf-split-empty">等待选择第 {{ splitIds.length + n }} 段视频</div></template>
              <template v-else-if="layout === 'pad_black'"><video :ref="el => bindPreview(el, 0)" :src="sourceUrl" muted playsinline preload="auto" class="rf-live-video rf-pad-live" @timeupdate="onPreviewTick"></video></template>
              <template v-else-if="layout === 'blur'"><video :ref="el => bindPreview(el, 0)" :src="sourceUrl" muted playsinline preload="auto" class="rf-live-video rf-blur-background" :style="blurBgStyle" @timeupdate="onPreviewTick"></video><video :ref="el => bindPreview(el, 1)" :src="sourceUrl" muted playsinline preload="auto" class="rf-live-video rf-blur-foreground"></video></template>
              <template v-else-if="layout === 'triptych'"><video v-for="(pos, i) in triGeometry.positions" :key="i" :ref="el => bindPreview(el, i)" :src="sourceUrl" muted playsinline preload="auto" class="rf-live-video rf-triptych-copy" :style="{ left: `${pos[0] / targetW * 100}%`, top: `${pos[1] / targetH * 100}%`, width: `${triGeometry.widths[i] / targetW * 100}%`, height: `${triGeometry.heights[i] / targetH * 100}%` }" @timeupdate="i === 0 && onPreviewTick()"></video></template>
            </div>
          </div>
          <div class="rf-preview-controls"><button type="button" class="rf-play" :aria-label="previewPlaying ? '暂停预览' : '播放预览'" @click="togglePreview"><svg class="jx-ic"><use :href="previewPlaying ? '#i-pause' : '#i-play'" /></svg></button><span class="rf-time">{{ fmtDuration(previewTime) }} / {{ fmtDuration(meta.duration) }}</span><input type="range" min="0" :max="meta.duration" step="0.02" :value="previewTime" aria-label="预览进度" @input="seekPreview"><span class="rf-muted-note">预览静音 · 导出保留原声</span></div>
        </div>
      </section>
    </div>
    <footer class="ref-module-bottom" aria-label="画幅重构状态"><span class="sb-item">源视频 <b>{{ meta ? `${meta.width}×${meta.height}` : '—' }}</b></span><i class="sb-sep"></i><span class="sb-item">目标 <b>{{ targetW }}×{{ targetH }}</b></span><i class="sb-sep"></i><span class="sb-item">适配 <b>{{ activeLayout.label }}</b></span><i class="sb-sep"></i><span class="sb-item">引擎 <b>FFmpeg · libx264</b></span><JxVramMeter /><JxTaskProgress :job="job" :progress="progress" /><span class="sb-state" :class="{ 'is-running': running }"><i></i><span>{{ statusText }}</span></span></footer>
  </main>
  <Teleport to="body"><Transition name="jx-drawer"><div v-if="videoPickerOpen" class="rf-picker-backdrop" @click.self="closeVideoPicker"><section class="rf-video-picker" role="dialog" aria-modal="true" aria-label="选择源视频"><header><div class="rf-picker-title"><span><svg class="jx-ic"><use :href="layout==='split_screen'?'#i-stack':'#i-film'"/></svg></span><div><h3>{{layout==='split_screen'?'选择3段分屏视频':'选择源视频'}}</h3><p>{{layout==='split_screen'?'点选顺序即三格顺序，最多3段；已选视频固定显示在顶部。':'点击目标视频后按「使用此视频」确认；取消不会改变当前源。'}}</p></div></div><button type="button" class="rf-picker-close" title="关闭选择器" aria-label="关闭选择器" :disabled="running" @click="closeVideoPicker">×</button></header>
<div class="rf-picker-toolbar"><label class="rf-picker-search"><svg class="jx-ic"><use href="#i-search"/></svg><input v-model="pickerQuery" type="search" placeholder="搜索视频文件名…" aria-label="搜索视频文件名"/></label><div class="rf-picker-origin" role="group" aria-label="视频来源筛选"><button v-for="o in [{id:'all',label:'全部'},{id:'library',label:'我的素材'},{id:'directory',label:'目录临时'}]" :key="o.id" type="button" :class="{ 'is-active':pickerOrigin===o.id }" @click="pickerOrigin=o.id as any">{{o.label}}</button></div><button type="button" class="jx-btn-outline is-small" :disabled="uploading||running" @click="pickerUpload"><svg class="jx-ic"><use href="#i-upload"/></svg>{{uploading?'导入中…':'上传视频'}}</button><button type="button" class="jx-btn-outline is-small" :disabled="uploading||running" title="从本地目录读取，不进入我的素材" @click="pickerPickDirectory"><svg class="jx-ic"><use href="#i-folder"/></svg>选目录</button></div>
<div class="rf-picker-pinned"><template v-if="layout==='split_screen'"><span v-if="!pickerSplitDraft.length" class="rf-picker-none">尚未选择分屏视频，请在下方点选3段</span><template v-else><div v-for="(id,i) in pickerSplitDraft" :key="id" class="rf-picker-chip"><span class="rf-chip-no">{{i+1}}</span><div class="rf-chip-thumb"><img :src="`/api/v1/assets/${encodeURIComponent(id)}/thumb`" alt=""/></div><b>{{allVideos.find(v=>v.id===id)?.filename||id}}</b><button type="button" title="移除" aria-label="移除已选视频" @click="removePickerSplit(id)">×</button></div></template><span class="rf-picker-count">已选 {{pickerSplitDraft.length}} / 3</span></template><template v-else><div v-if="pickerDraftSingle" class="rf-picker-chip"><span class="rf-chip-no">✓</span><div class="rf-chip-thumb"><img :src="`/api/v1/assets/${encodeURIComponent(pickerDraftSingle.id)}/thumb`" alt=""/></div><b>{{pickerDraftSingle.filename}}</b></div><span v-else class="rf-picker-none">请选择一个视频作为当前源</span><span class="rf-picker-count">{{pickerDraftSingle?'当前选择':'未选择'}}</span></template></div>
<div class="rf-picker-list"><div class="rf-picker-list-head"><span>视频素材</span><small>显示 {{pickerVideos.length}} / {{allVideos.length}} 个 · 仅展示真实存在的素材</small></div><div class="rf-picker-rows"><button v-for="v in pickerVideos" :key="v.id" type="button" class="rf-picker-row" :class="{ 'is-selected':layout==='split_screen'?pickerSplitDraft.includes(v.id):pickerDraft===v.id }" @click="pickVideoCandidate(v)"><span class="rf-picker-check"><svg v-if="layout==='split_screen'?pickerSplitDraft.includes(v.id):pickerDraft===v.id" class="jx-ic"><use href="#i-check"/></svg></span><span class="rf-picker-thumb"><img :src="`/api/v1/assets/${encodeURIComponent(v.id)}/thumb`" loading="lazy" decoding="async" :alt="v.filename"/><i v-if="layout==='split_screen'&&pickerSplitDraft.includes(v.id)" class="rf-picker-order">{{pickerSplitDraft.indexOf(v.id)+1}}</i></span><span class="rf-picker-file"><b>{{v.filename}}</b><small>{{fmtSize(v.size)}} · {{videoOrigin(v.id)}}</small></span><span v-if="pickerDraft===v.id" class="rf-picker-current-tag">当前源</span><span class="rf-picker-pick-label">{{(layout==='split_screen'?pickerSplitDraft.includes(v.id):pickerDraft===v.id)?'已选中':'点选'}}</span></button><div v-if="!pickerVideos.length" class="rf-picker-empty"><svg class="jx-ic"><use href="#i-film"/></svg><b>{{allVideos.length?'没有匹配的视频':'我的素材暂无视频'}}</b><small>{{allVideos.length?'请调整搜索词或来源筛选。':'可在上方上传视频；选择目录只作为当前模式临时素材。'}}</small></div></div></div>
<footer><span v-if="layout==='split_screen'">已选 {{pickerSplitDraft.length}} / 3 段。确认后右侧三格预览立即使用这些视频。</span><span v-else>确认后将重新初始化取景、关键帧和自动跟随设置。</span><div><button type="button" class="jx-btn-outline" :disabled="running" @click="closeVideoPicker">取消</button><button type="button" class="rf-picker-confirm" :disabled="running||uploading||(layout==='split_screen'?pickerSplitDraft.length!==3:!pickerDraft)" @click="confirmVideoPicker">{{layout==='split_screen'?'确认3段分屏':'使用此视频'}}</button></div></footer>
</section></div></Transition></Teleport>
  <JxDirectoryBrowser v-model="videoDirOpen" kind="video" @selected="onVideoDirectorySelected" />
</template>
