<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { jxApi, type VocalSeparateResult } from '@/api/jxClient'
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
const jobStore = useJxJobStore()
const completion = useJxCompletion()
const project = useJxProjectStore()
const { dropActive, dropUploading, dropEnter, dropLeave, dropFiles } = useJxLibraryDrop(['audio'], assets => { const first=assets[0]; if(first){selectedAudioId.value=first.id;showToast(`已导入我的素材并自动选中：${first.filename}${assets.length>1?`（共${assets.length}首）`:''}`,{success:true})} })
const { job, result, error, running, progress, cancelRequested, attach, cancel } = useJxQueuedJob<VocalSeparateResult>()
const selectedAudioId = ref('')
const outputFormat = ref<'wav'|'flac'|'mp3'>('wav'); const mp3Bitrate = ref(192)
const waveformCanvas = ref<HTMLCanvasElement|null>(null); const waveformState = ref<'idle'|'loading'|'ready'|'error'>('idle'); let waveformContext: AudioContext|null = null; let waveformToken = 0
const directoryAudios = ref<any[]>([]); const audioDirOpen = ref(false)
const audioOptions = computed(() => [...library.audio.value, ...directoryAudios.value])
function onAudioDirectorySelected(payload:any){ directoryAudios.value = payload.items.filter((x:any)=>x.kind==='audio'); const first=directoryAudios.value[0]; if(first){selectedAudioId.value=first.id; if(typeof result!=='undefined'){}; showToast(payload.count>1?`目录中找到 ${payload.count} 首音乐，已载入第 1 首：${first.filename}`:`已从目录选择音乐：${first.filename}`,{success:true})} }
const splitSeconds = ref<number | string>(0)
const uploading = ref(false)
const uploadInput = ref<HTMLInputElement | null>(null)
onBeforeUnmount(() => { waveformContext?.close(); waveformContext = null })

const selectedAudio = computed(() => audioOptions.value.find(a => a.id === selectedAudioId.value) || null)
const selectedSplit = computed(() => Math.max(0, Math.min(1800, Number(splitSeconds.value) || 0)))
const stageText = computed(() => job.value?.stage || '准备分离')
const messageText = computed(() => job.value?.message || 'Demucs 正在加载模型')
const splitChips = [0, 6, 10, 15, 30]
async function drawWaveform(id: string, size: number) {
  const token = ++waveformToken; waveformState.value = 'loading'
  try {
    const response = await fetch(`/api/v1/assets/${encodeURIComponent(id)}/audio?v=${size || 0}`); if (!response.ok) throw new Error('audio load failed')
    const buffer = await response.arrayBuffer(); if (token !== waveformToken) return
    const AudioCtor = window.AudioContext || (window as any).webkitAudioContext; waveformContext?.close(); waveformContext = new AudioCtor()
    const decoded = await waveformContext.decodeAudioData(buffer.slice(0)); if (token !== waveformToken) return
    await new Promise(resolve => setTimeout(resolve, 30))
    const canvas = waveformCanvas.value; if (!canvas) return
    const dpr = window.devicePixelRatio || 1; const w = Math.max(200, canvas.clientWidth || 260); const h = 54
    canvas.width = w * dpr; canvas.height = h * dpr; const ctx = canvas.getContext('2d'); if (!ctx) return
    ctx.scale(dpr, dpr); ctx.clearRect(0, 0, w, h)
    const channel = decoded.getChannelData(0), bars = Math.max(48, Math.floor(w / 3)), step = Math.max(1, Math.floor(channel.length / bars)); const mid = h / 2
    for (let i = 0; i < bars; i++) {
      let peak = 0; const start = i * step, end = Math.min(channel.length, start + step)
      for (let j = start; j < end; j += Math.max(1, Math.floor(step / 48))) peak = Math.max(peak, Math.abs(channel[j]))
      const bh = Math.max(1.5, Math.pow(peak, .72) * (h * .45)); const x = 4 + (i / bars) * (w - 8)
      ctx.fillStyle = i / bars < .62 ? '#6d9aff' : '#b184ff'; ctx.globalAlpha = .9
      ctx.beginPath(); ctx.roundRect(x, mid - bh, 1.8, bh * 2, 1); ctx.fill()
    }
    if (token === waveformToken) waveformState.value = 'ready'
  } catch { if (token === waveformToken) waveformState.value = 'error' }
}
watch(selectedAudioId, id => { waveformToken++; const item = selectedAudio.value; if (id && item) drawWaveform(id, item.size); else waveformState.value = 'idle' })
const deviceBadge = computed(() => {
  const h = project.health
  if (!h) return '本地推理'
  if (h.device === 'cuda') return `CUDA GPU · ${(h.device_name || '').replace('NVIDIA GeForce ', '') || 'NVIDIA'}`
  return h.fallback ? 'CPU · GPU 不可用自动回退' : '本地 CPU 推理'
})

function fmtSize(bytes: number): string {
  if (bytes > 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`
  return `${Math.max(1, Math.round(bytes / 1024))} KB`
}
function fmtTime(sec?: number | null): string {
  const s = Math.max(0, Math.floor(sec || 0))
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}
function pickAudio() {
  if (!uploading.value && !running.value) uploadInput.value?.click()
}
async function onUpload(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  uploading.value = true
  try {
    const asset = await library.uploadAudio(file)
    if (asset) {
      selectedAudioId.value = asset.id
      result.value = null
      showToast(`已导入音乐：${asset.filename}`, { success: true })
    }
  } catch (exc) {
    showToast(exc instanceof Error ? exc.message : String(exc), { duration: 5000 })
  } finally { uploading.value = false }
}
async function start() {
  if (!selectedAudioId.value) { showToast('请先选择或上传一首音乐'); return }
  const payload={audio_id:selectedAudioId.value,split_seconds:selectedSplit.value,output_format:outputFormat.value,bitrate:mp3Bitrate.value,batch_id:`vocal_${Date.now().toString(36)}`,batch_name:`人声分离 · ${outputFormat.value.toUpperCase()}`,batch_index:1,task_title:`人声分离 · ${selectedAudio.value?.filename||'音频'} · ${outputFormat.value.toUpperCase()}`}; const queued=await jobStore.enqueueApiJob(()=>jxApi.separateVocals(payload),payload.task_title); attach(queued)
}
onMounted(async () => {
  try {
    await library.refresh()
    if (!selectedAudioId.value) selectedAudioId.value = (library.audio.value.find(a => a.id === 'demo_luori_track') || library.audio.value[0])?.id || ''
  } catch (exc) { showToast(exc instanceof Error ? exc.message : String(exc)) }
})
</script>

<template>
<main class="jx-module jx-vocal ref-workspace" @dragenter.prevent="dropEnter" @dragleave.prevent="dropLeave" @dragover.prevent @drop.prevent="dropFiles"><Teleport to="body"><div v-if="dropActive" class="jx-drop-mask jx-mode-drop-mask"><div><svg class="jx-ic"><use href="#i-upload"/></svg><b>{{ dropUploading?'正在导入我的素材…':'松开放入音频，自动选中并开始准备' }}</b><small>支持 MP3 / WAV / M4A / FLAC / OGG / AAC，文件会进入我的素材 → 音乐</small></div></div></Teleport>
    <header class="jx-module-head">
      <div>
        <span class="jx-eyebrow">AI STEM SEPARATION · DEMUCS HYBRID TRANSFORMER</span>
        <h2><span class="jx-module-icon is-pink"><svg class="jx-ic"><use href="#i-mic" /></svg></span>音频人声与伴奏分离</h2>
        <p>上传 MP3 / WAV / M4A / FLAC，分离清晰人声 Vocals 与无损伴奏 No Vocals，并可选择按固定时长切成片段。</p>
      </div>
      <span class="jx-tech-badge" :title="project.health?.fallback_reason || project.health?.device_name"><span class="jx-live-dot"></span>Demucs htdemucs · {{ deviceBadge }}</span>
      <div class="ref-module-context"><span class="ref-tool-chip"><span>切片</span><b>{{ selectedSplit > 0 ? `${selectedSplit} 秒` : '整首不分片' }}</b></span><span class="ref-tool-chip"><span>输出</span><b>双轨 {{ outputFormat.toUpperCase() }}{{ outputFormat==='mp3'?` · ${mp3Bitrate} kbps`:outputFormat==='flac'?' · 无损压缩':' · PCM16' }}</b></span></div>
    </header>

    <div class="jx-module-grid is-vocal">
      <Teleport to="#ref035Rail"><aside class="jx-tool-panel">
        <input ref="uploadInput" type="file" accept=".mp3,.wav,.m4a,.flac,.ogg,.aac,audio/*" hidden @change="onUpload" />
        <section class="jx-tool-block">
          <div class="jx-tool-block-head"><span class="jx-tool-step">01</span><div><h3>选择音乐</h3><p>共享素材库，也会列出你在卡点页上传过的音乐</p></div></div>
          <div class="jx-pick-row" data-guide="vocal-source">
            <div class="jx-select-wrap"><svg class="jx-ic"><use href="#i-music" /></svg><select v-model="selectedAudioId" class="jx-select" :disabled="running" aria-label="选择待分离音乐"><option v-if="!library.audio.value.length" value="">暂无音频，请先上传</option><option v-for="a in audioOptions" :key="a.id" :value="a.id">{{ a.filename }}</option></select><svg class="jx-ic jx-select-chev"><use href="#i-chevdown" /></svg></div>
            <button type="button" class="jx-btn-outline" :disabled="uploading || running" @click="pickAudio">{{ uploading ? '上传中…' : '上传音乐' }}</button><button type="button" class="jx-btn-outline" :disabled="uploading || running" title="从本地文件夹读取音乐，不复制到我的素材" @click="audioDirOpen=true">选目录</button>
          </div>
          <div v-if="selectedAudio" class="jx-selected-meta"><span class="jx-source-icon"><svg class="jx-ic"><use href="#i-music" /></svg></span><div><b>{{ selectedAudio.filename }}</b><small>{{ fmtSize(selectedAudio.size) }} · 音频源文件</small></div><span class="jx-pill-green">已就绪</span></div>
          <div v-if="selectedAudio" class="jx-vocal-preview" data-guide="vocal-waveform"><div class="jx-vocal-wave-head"><span>真实音频波形预览</span><small>{{ waveformState==='loading'?'正在解析音频…':waveformState==='error'?'波形解析不可用，可直接使用下方播放器':'点击下方播放器可试听原曲' }}</small></div><div class="jx-vocal-wave"><canvas ref="waveformCanvas" aria-label="选中音乐的音频波形"></canvas><div v-if="waveformState==='loading'" class="jx-vocal-wave-loading">正在生成波形…</div></div><audio :key="selectedAudio.id+'-'+(selectedAudio.size||0)" :src="`/api/v1/assets/${encodeURIComponent(selectedAudio.id)}/audio?v=${selectedAudio.size||0}`" controls preload="metadata"></audio></div>
        </section>

        <section class="jx-tool-block">
          <div class="jx-tool-block-head"><span class="jx-tool-step">02</span><div><h3>切片时长</h3><p>输入 0 表示整首输出；大于 0 会同时按该秒数切片</p></div></div>
          <div class="jx-split-input" data-guide="vocal-split"><input v-model.number="splitSeconds" type="number" min="0" max="1800" step="1" class="jx-number-input" :disabled="running" aria-label="分割片段时长（秒）"><span>秒</span><div class="jx-chip-row"><button v-for="n in splitChips" :key="n" type="button" class="jx-chip" :class="{ 'is-active': selectedSplit === n }" :disabled="running" @click="splitSeconds = n">{{ n === 0 ? '不分片' : `${n}s` }}</button></div></div>
        </section>

        <section class="jx-tool-block jx-vocal-output-block" data-guide="vocal-format">
          <div class="jx-tool-block-head"><span class="jx-tool-step">03</span><div><h3>输出格式</h3><p>人声、伴奏以及切片都统一使用所选格式</p></div></div>
          <div class="jx-vocal-formats" role="group" aria-label="人声分离输出格式"><button v-for="f in [{id:'wav',name:'WAV',desc:'无损 PCM16 · 适合再剪辑'},{id:'flac',name:'FLAC',desc:'无损压缩 · 体积更小'},{id:'mp3',name:'MP3',desc:'有损压缩 · 方便分享'}]" :key="f.id" type="button" :class="{ 'is-active':outputFormat===f.id }" :disabled="running" @click="outputFormat=f.id as any"><b>{{f.name}}</b><small>{{f.desc}}</small></button></div>
          <div v-if="outputFormat==='mp3'" class="jx-vocal-bitrate"><span>MP3 码率</span><div><button v-for="n in [128,192,320]" :key="n" type="button" :class="{ 'is-active':mp3Bitrate===n }" :disabled="running" @click="mp3Bitrate=n">{{n}} kbps</button></div><small>{{mp3Bitrate===128?'体积最小，适合快速分享':mp3Bitrate===192?'均衡推荐，兼顾体积与听感':'最高码率，保留更多细节'}}</small></div>
          <p class="jx-vocal-format-note">WAV：PCM 16-bit，无损且兼容性最好；FLAC：无损压缩；MP3：libmp3lame 编码，码率越高音质越好、文件越大。</p>
        </section>

        <div class="jx-tool-note"><svg class="jx-ic"><use href="#i-sparkles" /></svg><div><b>Demucs htdemucs · 双轨输出 · {{ deviceBadge }}</b><span>Waveform-domain Hybrid Transformer，鼓 / 贝斯 / 其他合并为伴奏。{{ project.health?.device === 'cuda' ? '默认优先 NVIDIA CUDA，首次启动后台预热内核；若 GPU 异常会自动清理显存并用 CPU 重试。' : '当前使用 CPU；没有可用 CUDA 时任务仍会继续完成。' }}</span></div></div>
        <button type="button" class="jx-module-primary is-pink" data-guide="vocal-start" :disabled="running || !selectedAudio" @click="start"><svg v-if="!running" class="jx-ic"><use href="#i-mic" /></svg><svg v-else class="jx-ic jx-spin-ic"><use href="#i-loader" /></svg>{{ running ? `${stageText} · ${Math.round(progress)}%` : '开始分离并加入队列' }}</button>
        <button v-if="running" type="button" class="jx-cancel-wide" :disabled="cancelRequested" @click="cancel">{{ cancelRequested ? '正在取消…' : '取消任务' }}</button>
        <p v-if="error" class="jx-error-box"><svg class="jx-ic"><use href="#i-info" /></svg>{{ error }}</p>
      </aside></Teleport>

      <section class="jx-tool-stage">
        <div v-if="running" class="jx-tool-progress">
          <div class="jx-tool-orb is-pink"><span class="jx-wave-bars"><i></i><i></i><i></i><i></i><i></i><i></i><i></i></span></div>
          <span class="jx-eyebrow">DEMUCS · SEPARATING STEMS</span>
          <h3>{{ stageText }}</h3><p>{{ messageText }}</p>
          <div class="jx-progress-long"><i :style="{ width: `${Math.max(8, progress)}%` }"></i></div><b class="jx-progress-num">{{ Math.round(progress) }}%</b>
          <small>AI 推理期间需要完整读取音频；结束前请保持页面开启。</small>
        </div>
        <div v-else-if="result" class="jx-result-enter">
          <div class="jx-result-head"><div><span class="jx-eyebrow">SEPARATION COMPLETE</span><h3>{{ result.title }}</h3><p>{{ result.duration.toFixed(1) }} 秒 · {{ result.engine }} · {{ result.device_used === 'cuda' ? 'CUDA GPU' : 'CPU' }}{{ result.inference_ms ? ` 推理 ${(result.inference_ms / 1000).toFixed(2)} 秒` : '' }} · 实际耗时 {{ result.elapsed_seconds.toFixed(1) }} 秒 · 44.1 kHz {{ (result.output_format || 'wav').toUpperCase() }}{{ result.output_format === 'mp3' ? ' · ' + result.bitrate + ' kbps' : '' }}</p></div><span class="jx-pill-green"><svg class="jx-ic"><use href="#i-check" /></svg>分离完成</span></div>
          <p v-if="result.fallback_reason" class="jx-param-tip jx-gpu-fallback-note" :title="result.fallback_reason"><b>已自动回退 CPU：</b>{{ result.fallback_reason }}</p>
          <div class="jx-stem-grid">
            <article class="jx-stem-card is-vocals"><div class="jx-stem-top"><span class="jx-stem-icon"><svg class="jx-ic"><use href="#i-mic" /></svg></span><div><h4>人声 <small>Vocals</small></h4><p>主唱 / 和声 · 干净人声轨</p></div><a class="jx-download-btn" :href="result.vocals.url" :download="result.vocals.filename" title="下载人声 WAV"><svg class="jx-ic"><use href="#i-download" /></svg></a></div><audio class="jx-audio-native" controls preload="metadata" :src="result.vocals.url"></audio><div class="jx-stem-foot"><span>{{ result.vocals.filename }}</span><span>{{ fmtSize(result.vocals.size) }} · {{ fmtTime(result.vocals.duration) }}</span></div></article>
            <article class="jx-stem-card is-acc"><div class="jx-stem-top"><span class="jx-stem-icon"><svg class="jx-ic"><use href="#i-music" /></svg></span><div><h4>伴奏 <small>No Vocals</small></h4><p>鼓 + 贝斯 + 其他乐器混合轨</p></div><a class="jx-download-btn" :href="result.accompaniment.url" :download="result.accompaniment.filename" title="下载伴奏 WAV"><svg class="jx-ic"><use href="#i-download" /></svg></a></div><audio class="jx-audio-native" controls preload="metadata" :src="result.accompaniment.url"></audio><div class="jx-stem-foot"><span>{{ result.accompaniment.filename }}</span><span>{{ fmtSize(result.accompaniment.size) }} · {{ fmtTime(result.accompaniment.duration) }}</span></div></article>
          </div>
          <div v-if="result.segments.length" class="jx-segments-block">
            <div class="jx-segments-head"><div><h4><svg class="jx-ic"><use href="#i-cut" /></svg>固定时长切片</h4><p>每 {{ result.split_seconds }} 秒一组 · 共 {{ result.segments.length }} 组 · 人声与伴奏同时切分</p></div><span class="jx-soft-badge">{{ result.segments.length }} × 2 个 WAV</span></div>
            <div class="jx-segment-list">
              <div v-for="seg in result.segments" :key="seg.index" class="jx-segment-row">
                <span class="jx-segment-index">{{ String(seg.index).padStart(2, '0') }}</span>
                <div class="jx-segment-main"><b>{{ fmtTime(seg.start) }} → {{ fmtTime(seg.end) }}</b><small>{{ fmtSize(seg.vocals.size + seg.accompaniment.size) }} · {{ seg.end - seg.start }} 秒</small></div>
                <span class="jx-seg-tag is-vocals">人声</span><audio class="jx-audio-mini" controls preload="none" :src="seg.vocals.url"></audio>
                <span class="jx-seg-tag is-acc">伴奏</span><audio class="jx-audio-mini" controls preload="none" :src="seg.accompaniment.url"></audio>
                <a class="jx-download-btn" :href="seg.vocals.url" :download="seg.vocals.filename" title="下载该段人声"><svg class="jx-ic"><use href="#i-download" /></svg></a>
              </div>
            </div>
          </div>
        </div>
        <div v-else class="jx-tool-empty">
          <div class="jx-empty-vinyl"><span class="jx-vinyl-disc"></span><span class="jx-vinyl-cover"><svg class="jx-ic"><use href="#i-mic" /></svg></span></div>
          <span class="jx-eyebrow">READY TO SEPARATE</span><h3>把一首歌，拆成两条干净的轨</h3><p>选择音乐并点击「开始分离并加入队列」。<br>完成后可分别试听人声与伴奏，或下载 WAV 继续精修。</p>
          <div class="jx-flow-steps"><span><i>1</i>选择音乐</span><b>→</b><span><i>2</i>Demucs 分离</span><b>→</b><span><i>3</i>试听 / 切片 / 下载</span></div>
        </div>
      </section>
    </div>
    <footer class="ref-module-bottom" aria-label="人声分离状态">
      <span class="sb-item">源文件 <b>{{ selectedAudio?.filename || '未选择' }}</b></span><i class="sb-sep"></i>
      <span class="sb-item">切片时长 <b>{{ selectedSplit > 0 ? `${selectedSplit} 秒` : '整首' }}</b></span><i class="sb-sep"></i>
      <span class="sb-item">输出格式 <b>44.1 kHz WAV</b></span><i class="sb-sep"></i>
      <span class="sb-item">切片数量 <b>{{ selectedSplit > 0 ? `${result?.segments.length ?? Math.ceil((selectedAudio?.duration || 0) / selectedSplit)} 组` : '不分片' }}</b></span><i class="sb-sep"></i>
      <span class="sb-item">模型 <b>Demucs htdemucs</b></span>
      <JxVramMeter />
      <JxTaskProgress :job="job" :progress="progress" />
      <span class="sb-state" :class="{ 'is-running': running }"><i></i><span>{{ running ? `${stageText} · ${Math.round(progress)}%` : result ? `分离完成 · ${result.device_used === 'cuda' ? 'CUDA GPU' : 'CPU'} · ${result.elapsed_seconds.toFixed(1)} 秒` : '就绪 · 本地推理已准备' }}</span></span>
    </footer>
  </main>
  <JxDirectoryBrowser v-model="audioDirOpen" kind="audio" @selected="onAudioDirectorySelected" />
</template>
