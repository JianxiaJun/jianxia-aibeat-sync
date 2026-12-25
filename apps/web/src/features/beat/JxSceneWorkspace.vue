<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { jxApi, type LibraryAsset, type SceneSplitResult } from '@/api/jxClient'
import { useJxLibrary } from '@/composables/useJxLibrary'
import { useJxQueuedJob } from '@/composables/useJxQueuedJob'
import { showToast } from '@/composables/useJxToast'
import { useJxJobStore } from '@/stores/useJxJobStore'
import { useJxCompletion } from '@/composables/useJxCompletion'
import { useJxLibraryDrop } from '@/composables/useJxLibraryDrop'
import { useJxProjectStore } from '@/stores/useJxProjectStore'
import JxVramMeter from './JxVramMeter.vue'
import JxTaskProgress from './JxTaskProgress.vue'
import JxDirectoryBrowser from './JxDirectoryBrowser.vue'

const library = useJxLibrary()
const { dropActive, dropUploading, dropEnter, dropLeave, dropFiles } = useJxLibraryDrop(['video'], assets => { const ids=assets.map(a=>a.id); selectedIds.value=Array.from(new Set([...selectedIds.value,...ids])).slice(0,12); showToast(`已导入我的素材→视频并自动勾选 ${Math.min(ids.length,12)} 个${ids.length>12?'（队列上限12个）':''}`,{success:true}) })
const directoryVideos = ref<LibraryAsset[]>([]); const videoDirOpen = ref(false)
function onVideoDirectorySelected(payload:any){ const incoming=(payload.items||[]).filter((x:any)=>x.kind==='video') as LibraryAsset[]; directoryVideos.value=incoming; selectedIds.value=incoming.slice(0,12).map(x=>x.id); showToast(`已从目录读取 ${incoming.length} 个视频${incoming.length>12?'，最多载入前12个':''}，仅当前模式可用`,{success:true}) }
const jobStore = useJxJobStore()
const completion = useJxCompletion()
const projectStore = useJxProjectStore()
const { job, result, error, running, progress, cancelRequested, attach, cancel } = useJxQueuedJob<SceneSplitResult>()
const selectedIds = ref<string[]>([])
const threshold = ref(27)
const minFrames = ref(15)
const reencode = ref(true)
const uploading = ref(false)
const uploadInput = ref<HTMLInputElement | null>(null)

const chosen = computed(() => selectedIds.value.length)
const orderedVideos = computed(() => [...library.videos.value, ...directoryVideos.value].sort((a, b) => {
  const ad = a.id.startsWith('loc_') && ['07-', '08-'].some(p => a.filename.startsWith(p)) ? 0 : 1
  const bd = b.id.startsWith('loc_') && ['07-', '08-'].some(p => b.filename.startsWith(p)) ? 0 : 1
  return ad - bd
}))

function fmtTime(sec: number): string {
  const s = Math.max(0, sec)
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(Math.floor(s % 60)).padStart(2, '0')}.${String(Math.floor((s % 1) * 10))}`
}
function fmtSize(bytes: number): string {
  return bytes > 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`
}
function toggleVideo(id: string) {
  if (running.value) return
  const i = selectedIds.value.indexOf(id)
  if (i >= 0) selectedIds.value.splice(i, 1)
  else if (selectedIds.value.length < 12) selectedIds.value.push(id)
}
function pickVideos() { if (!running.value && !uploading.value) uploadInput.value?.click() }
async function onUpload(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  if (!files.length) return
  uploading.value = true
  try {
    const count = await library.uploadVideos(files)
    if (count) {
      const newest = library.videos.value.slice(0, count).map(v => v.id)
      selectedIds.value = Array.from(new Set([...selectedIds.value, ...newest])).slice(0, 12)
      showToast(`已导入 ${count} 个视频并加入分割队列`, { success: true })
    } else showToast('选中的文件里没有可用视频格式')
  } catch (exc) { showToast(exc instanceof Error ? exc.message : String(exc), { duration: 5000 }) }
  finally { uploading.value = false }
}
async function start() {
  if (!selectedIds.value.length) { showToast('请先上传或勾选至少一个视频'); return }
  const payload={video_ids:[...selectedIds.value],threshold:Number(threshold.value),min_scene_frames:Math.round(Number(minFrames.value)),reencode:reencode.value,batch_id:`scene_${Date.now().toString(36)}`,batch_name:`镜头分割 · ${chosen.value}个视频`,batch_index:1,task_title:`镜头分割 · ${chosen.value}个视频 · 阈值${threshold.value}`}; const queued=await jobStore.enqueueApiJob(()=>jxApi.splitScenes(payload),payload.task_title); attach(queued)
}
onMounted(async () => {
  try {
    await library.refresh()
    // Default to the two original demo clips so the workspace is immediately usable.
    const demo = library.videos.value.filter(v => v.id.startsWith('loc_') && ['07-', '08-'].some(p => v.filename.startsWith(p)))
    const defaults = (demo.length ? demo : library.videos.value.slice(0, 2)).map(v => v.id)
    selectedIds.value = defaults
    const handed = projectStore.takePendingReframe()
    if (handed && library.videos.value.some(v => v.id === handed)) selectedIds.value = [handed]
    const bundle = projectStore.takeLibraryAssets('scenes')
    if (bundle) { const picked = bundle.mediaIds.filter(id => library.videos.value.some(v => v.id === id)).slice(0,12); if (picked.length) selectedIds.value = picked }
  } catch (exc) { showToast(exc instanceof Error ? exc.message : String(exc)) }
})
</script>

<template>
<main class="jx-module jx-scenes ref-workspace" @dragenter.prevent="dropEnter" @dragleave.prevent="dropLeave" @dragover.prevent @drop.prevent="dropFiles"><Teleport to="body"><div v-if="dropActive" class="jx-drop-mask jx-mode-drop-mask"><div><svg class="jx-ic"><use href="#i-upload"/></svg><b>{{ dropUploading?'正在导入我的素材…':'松开放入视频，自动加入我的素材并勾选' }}</b><small>支持一次拖入多个视频，最多自动勾选12个待分割素材</small></div></div></Teleport>
    <header class="jx-module-head">
      <div>
        <span class="jx-eyebrow">SCENE DETECTION · PYSCENEDETECT CONTENT DETECTOR</span>
        <h2><span class="jx-module-icon is-blue"><svg class="jx-ic"><use href="#i-film" /></svg></span>视频场景分割</h2>
        <p>按画面内容切换点检测镜头，把长视频或一批素材精确切成独立片段，每个镜头重新编码为 H.264 / AAC MP4。</p>
      </div>
      <span class="jx-tech-badge"><span class="jx-live-dot"></span>PySceneDetect 0.6.7 · OpenCV · 精确重编码</span>
      <div class="ref-module-context"><span class="ref-tool-chip"><span>待分割</span><b>{{ chosen }} 个视频</b></span><span class="ref-tool-chip"><span>检测阈值</span><b>{{ threshold }}</b></span></div>
    </header>
    <div class="jx-module-grid is-scenes">
      <Teleport to="#ref035Rail"><aside class="jx-tool-panel">
        <input ref="uploadInput" type="file" multiple accept=".mp4,.mov,.mkv,.webm,.avi,.m4v,.flv,.wmv,video/*" hidden @change="onUpload" />
        <section class="jx-tool-block">
          <div class="jx-tool-block-head"><span class="jx-tool-step">01</span><div><h3>待分割视频 <small>{{ chosen }} / 12 已选</small></h3><p>支持批量，一次最多 12 个视频</p></div><button type="button" class="jx-btn-outline is-small" :disabled="running || uploading" title="从本地文件夹读取视频，不复制到我的素材" @click="videoDirOpen=true">选目录</button><button type="button" class="jx-btn-outline is-small" :disabled="running || uploading" @click="pickVideos"><svg class="jx-ic"><use href="#i-upload" /></svg>{{ uploading ? '导入中…' : '上传视频' }}</button></div>
          <div class="jx-asset-list">
            <button v-for="v in orderedVideos" :key="v.id" type="button" class="jx-asset-row" :class="{ 'is-selected': selectedIds.includes(v.id) }" :disabled="running" @click="toggleVideo(v.id)">
              <span class="jx-check-box"><svg class="jx-ic"><use href="#i-check" /></svg></span>
              <span class="jx-asset-thumb is-cover"><img :src="`/api/v1/assets/${encodeURIComponent(v.id)}/thumb`" loading="lazy" decoding="async" :alt="v.filename"/></span>
              <span class="jx-asset-info"><b>{{ v.filename }}</b><small>{{ fmtSize(v.size) }} · {{ v.source === 'demo' ? '原创示例视频' : '本地素材' }}</small></span>
            </button>
            <div v-if="!orderedVideos.length && !library.loading.value" class="jx-inline-empty">还没有视频素材，请点「上传视频」或「选目录」。</div>
          </div>
        </section>
        <section class="jx-tool-block">
          <div class="jx-tool-block-head"><span class="jx-tool-step">02</span><div><h3>场景检测参数</h3><p>ContentDetector 对画面内容变化打分</p></div></div>
          <div class="jx-field-grid two">
            <label class="jx-field"><span>检测阈值 <em>越低越敏感，检出镜头越多</em></span><input v-model.number="threshold" data-guide="scene-threshold" class="jx-number-input" type="number" min="1" max="100" step="0.5" :disabled="running"><small>默认 27 · 常用 20–35</small></label>
            <label class="jx-field"><span>最小场景长度（帧） <em>避免过短镜头</em></span><input v-model.number="minFrames" data-guide="scene-min-frames" class="jx-number-input" type="number" min="1" max="900" step="1" :disabled="running"><small>默认 15 帧 · 30fps 约 0.5 秒</small></label>
          </div>
          <label class="jx-switch-row" data-guide="scene-reencode"><input v-model="reencode" type="checkbox" :disabled="running"><span class="jx-switch"><i></i></span><div><b>精确重编码模式</b><small>切点帧级准确、无黑帧无重复；关闭则流拷贝更快但受关键帧限制</small></div></label>
        </section>
        <div class="jx-tool-note"><svg class="jx-ic"><use href="#i-scissors" /></svg><div><b>输出的每个镜头都是独立 MP4</b><span>保存至 output/scenes/任务ID，命名如 片名_scene_001.mp4，可直接用于卡点或二次剪辑。</span></div></div>
        <button type="button" class="jx-module-primary" data-guide="scene-start" :disabled="running || !chosen" @click="start"><svg v-if="!running" class="jx-ic"><use href="#i-scissors" /></svg><svg v-else class="jx-ic jx-spin-ic"><use href="#i-loader" /></svg>{{ running ? `${job?.stage || '检测中'} · ${Math.round(progress)}%` : `分割并加入队列${chosen ? ` · ${chosen} 个视频` : ''}` }}</button>
        <button v-if="running" type="button" class="jx-cancel-wide" :disabled="cancelRequested" @click="cancel">{{ cancelRequested ? '正在取消…' : '取消任务' }}</button>
        <p v-if="error" class="jx-error-box"><svg class="jx-ic"><use href="#i-info" /></svg>{{ error }}</p>
      </aside></Teleport>

      <section class="jx-tool-stage">
        <div v-if="running" class="jx-tool-progress is-compact">
          <div class="jx-tool-orb is-blue"><svg class="jx-ic jx-spin-ic"><use href="#i-film" /></svg></div>
          <span class="jx-eyebrow">SCENE DETECTION IN PROGRESS</span><h3>{{ job?.stage }}</h3><p>{{ job?.message }}</p>
          <div class="jx-progress-long"><i :style="{ width: `${Math.max(5, progress)}%` }"></i></div><b class="jx-progress-num">{{ Math.round(progress) }}%</b>
        </div>
        <div v-else-if="result" class="jx-result-enter">
          <div class="jx-result-head"><div><span class="jx-eyebrow">SCENE SPLIT COMPLETE</span><h3>{{ result.total_clips }} 个镜头已生成</h3><p>{{ result.detector }} · 阈值 {{ result.threshold }} · 最小 {{ result.min_scene_frames }} 帧（{{ result.min_scene_seconds }}s）· {{ result.elapsed_seconds.toFixed(1) }} 秒</p></div><span class="jx-pill-green"><svg class="jx-ic"><use href="#i-check" /></svg>精确重编码完成</span></div>
          <div v-for="input in result.inputs" :key="input.video_id" class="jx-scene-group">
            <div class="jx-scene-source"><span class="jx-source-icon"><svg class="jx-ic"><use href="#i-film" /></svg></span><div><b>{{ input.filename }}</b><small>{{ input.width }} × {{ input.height }} · {{ input.fps }} FPS · {{ input.source_duration.toFixed(2) }} 秒 → {{ input.scenes.length }} 个镜头</small></div></div>
            <div class="jx-scene-grid">
              <article v-for="clip in input.scenes" :key="clip.index" class="jx-scene-card">
                <div class="jx-scene-video"><video :src="clip.url" controls preload="metadata" playsinline></video><span class="jx-scene-num">#{{ String(clip.index).padStart(2, '0') }}</span></div>
                <div class="jx-scene-card-foot"><div><b>镜头 {{ String(clip.index).padStart(3, '0') }}</b><small>{{ fmtTime(clip.start) }} → {{ fmtTime(clip.end) }} · {{ clip.duration.toFixed(2) }}s · {{ fmtSize(clip.size) }}</small></div><a class="jx-download-btn" :href="clip.url" :download="clip.filename" :title="`下载 ${clip.filename}`"><svg class="jx-ic"><use href="#i-download" /></svg></a></div>
              </article>
            </div>
          </div>
        </div>
        <div v-else class="jx-tool-empty">
          <div class="jx-empty-film"><span></span><span></span><span></span><span></span><span></span></div>
          <span class="jx-eyebrow">FRAME-ACCURATE SHOT SPLITTING</span><h3>一条长视频，拆成一组干净镜头</h3><p>左侧勾选或上传视频，设置检测阈值与最小镜头长度，再点击「分割并加入队列」。<br>右侧会按源视频分组展示每个镜头，可直接播放与下载。</p>
          <div class="jx-flow-steps"><span><i>1</i>扫描内容分数</span><b>→</b><span><i>2</i>定位镜头边界</span><b>→</b><span><i>3</i>逐镜头重编码</span></div>
        </div>
      </section>
    </div>
    <footer class="ref-module-bottom" aria-label="镜头分割状态">
      <span class="sb-item">已选视频 <b>{{ chosen }} / 12</b></span><i class="sb-sep"></i>
      <span class="sb-item">检测阈值 <b>{{ threshold }}</b></span><i class="sb-sep"></i>
      <span class="sb-item">最短场景 <b>{{ minFrames }} 帧</b></span><i class="sb-sep"></i>
      <span class="sb-item">输出模式 <b>{{ reencode ? '精确重编码' : '流拷贝' }}</b></span><i class="sb-sep"></i>
      <span class="sb-item">分割引擎 <b>PySceneDetect</b></span>
      <JxVramMeter />
      <JxTaskProgress :job="job" :progress="progress" />
      <span class="sb-state" :class="{ 'is-running': running }"><i></i><span>{{ running ? `${job?.stage || '正在检测'} · ${Math.round(progress)}%` : result ? `分割完成 · ${result.total_clips} 个镜头` : '就绪 · 等待分割' }}</span></span>
    </footer>
  </main>
  <JxDirectoryBrowser v-model="videoDirOpen" kind="video" @selected="onVideoDirectorySelected" />
</template>
