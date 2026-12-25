<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { jxApi, type AudioOutFormat, type AudioProcessRequest, type AudioProcessResult, type AudioToolMode } from '@/api/jxClient'
import { useJxLibrary } from '@/composables/useJxLibrary'
import { useJxQueuedJob } from '@/composables/useJxQueuedJob'
import { showToast } from '@/composables/useJxToast'
import { useJxJobStore } from '@/stores/useJxJobStore'
import { useJxCompletion } from '@/composables/useJxCompletion'
import { useJxLibraryDrop } from '@/composables/useJxLibraryDrop'
import JxVramMeter from './JxVramMeter.vue'
import JxTaskProgress from './JxTaskProgress.vue'
import JxDirectoryBrowser from './JxDirectoryBrowser.vue'

const library = useJxLibrary()
const jobStore = useJxJobStore()
const completion = useJxCompletion()
const { dropActive, dropUploading, dropEnter, dropLeave, dropFiles } = useJxLibraryDrop(['audio'], assets => { const first=assets[0]; if(first){selectedAudioId.value=first.id;showToast(`已导入我的素材并自动选中：${first.filename}${assets.length>1?`（共${assets.length}首）`:''}`,{success:true})} })
const { job, result, error, running, progress, cancelRequested, attach, cancel } = useJxQueuedJob<AudioProcessResult>()
const selectedAudioId = ref('')
const directoryAudios = ref<any[]>([]); const audioDirOpen = ref(false)
const audioOptions = computed(() => [...library.audio.value, ...directoryAudios.value])
function onAudioDirectorySelected(payload:any){ directoryAudios.value = payload.items.filter((x:any)=>x.kind==='audio'); const first=directoryAudios.value[0]; if(first){selectedAudioId.value=first.id; if(typeof result!=='undefined'){}; showToast(payload.count>1?`目录中找到 ${payload.count} 首音乐，已载入第 1 首：${first.filename}`:`已从目录选择音乐：${first.filename}`,{success:true})} }
const mode = ref<AudioToolMode>('composite')
const startTime = ref<number | string>(0)
const endTime = ref<number | string>('')
const volumeDb = ref(0)
const normalize = ref(false)
const fadeIn = ref(0)
const fadeOut = ref(0)
const pitch = ref(0)
const tempo = ref(1)
const effect = ref<'reverb' | 'echo' | 'chorus' | 'warm'>('reverb')
const denoise = ref(18)
const silenceDb = ref(-38)
const topDb = ref(35)
const minSeg = ref(0.6)
const format = ref<AudioOutFormat>('mp3')
const bitrate = ref<'128k' | '192k' | '256k' | '320k'>('192k')
const uploading = ref(false)
const uploadInput = ref<HTMLInputElement | null>(null)

const modes: { id: AudioToolMode; label: string; icon: string; desc: string }[] = [
  { id: 'composite', label: '综合处理', icon: 'sparkles', desc: '组合基础编辑' },
  { id: 'trim', label: '裁剪', icon: 'crop', desc: '截取时间段' },
  { id: 'volume', label: '音量调节', icon: 'volume', desc: '增益与响度' },
  { id: 'fade', label: '淡入淡出', icon: 'fade', desc: '平滑首尾' },
  { id: 'silence_remove', label: '静音移除', icon: 'eraser', desc: '去掉停顿' },
  { id: 'pitch_tempo', label: '变调变速', icon: 'activity', desc: 'Rubber Band' },
  { id: 'effects', label: '添加特效', icon: 'wand', desc: '混响 / 回声' },
  { id: 'denoise', label: '降噪处理', icon: 'shield', desc: 'FFT 降噪' },
  { id: 'smart_split', label: '智能分割', icon: 'cut', desc: '按停顿分段' },
]
const effects = [
  { id: 'reverb' as const, name: '录音棚混响', desc: '空间感 · 短反射' },
  { id: 'echo' as const, name: '立体回声', desc: '延迟拖尾 220ms' },
  { id: 'chorus' as const, name: '合唱效果', desc: '加厚人声 / 合成器' },
  { id: 'warm' as const, name: '温暖低音', desc: '低音增强 + 轻压缩' },
]
const currentMode = computed(() => modes.find(m => m.id === mode.value)!)
const selectedAudio = computed(() => audioOptions.value.find(a => a.id === selectedAudioId.value) || null)
const showBasics = computed(() => ['composite', 'trim', 'volume', 'fade'].includes(mode.value))
const needDuration = computed(() => ['composite', 'trim', 'fade'].includes(mode.value) || fadeIn.value > 0 || fadeOut.value > 0)

function fmtSize(bytes: number): string { return bytes > 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(2)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB` }
function fmtDur(sec?: number | null): string { const s = Math.max(0, sec || 0); return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(Math.floor(s % 60)).padStart(2, '0')}.${String(Math.floor((s % 1) * 10))}` }
function num(v: number | string | null | undefined): number | null { if (v === '' || v === null || v === undefined) return null; const n = Number(v); return Number.isFinite(n) ? n : null }
function pickAudio() { if (!running.value && !uploading.value) uploadInput.value?.click() }
async function onUpload(event: Event) {
  const input = event.target as HTMLInputElement; const file = input.files?.[0]; input.value = ''; if (!file) return
  uploading.value = true
  try { const a = await library.uploadAudio(file); if (a) { selectedAudioId.value = a.id; result.value = null; showToast(`已导入音频：${a.filename}`, { success: true }) } }
  catch (exc) { showToast(exc instanceof Error ? exc.message : String(exc), { duration: 5000 }) } finally { uploading.value = false }
}
function buildPayload(): AudioProcessRequest {
  return {
    audio_id: selectedAudioId.value, mode: mode.value, start_time: num(startTime.value), end_time: num(endTime.value),
    volume_db: Number(volumeDb.value), normalize: normalize.value, fade_in: Number(fadeIn.value), fade_out: Number(fadeOut.value),
    pitch_semitones: Number(pitch.value), tempo: Number(tempo.value), effect: effect.value, denoise_strength: Number(denoise.value),
    silence_db: Number(silenceDb.value), split_top_db: Number(topDb.value), min_segment_seconds: Number(minSeg.value),
    output_format: format.value, mp3_bitrate: bitrate.value,
  }
}
async function start() {
  if (!selectedAudioId.value) { showToast('请先选择或上传音频'); return }
  const payload={...buildPayload(),batch_id:`tool_${Date.now().toString(36)}`,batch_name:`音频工具箱 · ${currentMode.value.label}`,batch_index:1,task_title:`音频处理 · ${currentMode.value.label} · ${selectedAudio.value?.filename||'音频'}`}; const queued=await jobStore.enqueueApiJob(()=>jxApi.processAudio(payload),payload.task_title); attach(queued)
}
onMounted(async () => {
  try { await library.refresh(); if (!selectedAudioId.value) selectedAudioId.value = (library.audio.value.find(a => a.id === 'demo_luori_track') || library.audio.value[0])?.id || '' }
  catch (exc) { showToast(exc instanceof Error ? exc.message : String(exc)) }
})
</script>

<template>
<main class="jx-module jx-audiotools ref-workspace" @dragenter.prevent="dropEnter" @dragleave.prevent="dropLeave" @dragover.prevent @drop.prevent="dropFiles"><Teleport to="body"><div v-if="dropActive" class="jx-drop-mask jx-mode-drop-mask"><div><svg class="jx-ic"><use href="#i-upload"/></svg><b>{{ dropUploading?'正在导入我的素材…':'松开放入音频，自动选中并开始准备' }}</b><small>文件会分类进入我的素材 → 音乐，可继续添加多首再逐项提交队列</small></div></div></Teleport>
    <header class="jx-module-head">
      <div>
        <span class="jx-eyebrow">AUDIO TOOLBOX · FFMPEG DSP + LIBROSA</span>
        <h2><span class="jx-module-icon is-violet"><svg class="jx-ic"><use href="#i-sliders" /></svg></span>音频处理工具箱</h2>
        <p>裁剪、音量、淡入淡出、静音移除、变调变速、混响效果、FFT 降噪、静音智能分割与格式转换，输出全部为真实可用的音频文件。</p>
      </div>
      <span class="jx-tech-badge"><span class="jx-live-dot"></span>9 种处理模式 · MP3 / WAV / OGG / FLAC</span>
      <div class="ref-module-context"><span class="ref-tool-chip"><span>处理模式</span><b>{{ currentMode.label }}</b></span><span class="ref-tool-chip"><span>输出格式</span><b>{{ format.toUpperCase() }}</b></span></div>
    </header>
    <div class="jx-module-grid is-audiotools">
      <Teleport to="#ref035Rail"><aside class="jx-tool-panel is-scroll">
        <input ref="uploadInput" type="file" accept=".mp3,.wav,.m4a,.flac,.ogg,.aac,audio/*" hidden @change="onUpload" />
        <section class="jx-tool-block">
          <div class="jx-tool-block-head"><span class="jx-tool-step">01</span><div><h3>输入音频</h3><p>从素材库选择，或上传新的音乐 / 录音</p></div></div>
          <div class="jx-pick-row"><div class="jx-select-wrap"><svg class="jx-ic"><use href="#i-music" /></svg><select v-model="selectedAudioId" class="jx-select" :disabled="running"><option v-if="!library.audio.value.length" value="">暂无音频</option><option v-for="a in audioOptions" :key="a.id" :value="a.id">{{ a.filename }}</option></select><svg class="jx-ic jx-select-chev"><use href="#i-chevdown" /></svg></div><button type="button" class="jx-btn-outline" :disabled="running || uploading" @click="pickAudio">{{ uploading ? '上传中…' : '上传音频' }}</button><button type="button" class="jx-btn-outline" :disabled="uploading || running" title="从本地文件夹读取音乐，不复制到我的素材" @click="audioDirOpen=true">选目录</button></div>
          <div v-if="selectedAudio" class="jx-selected-meta is-compact"><span class="jx-source-icon"><svg class="jx-ic"><use href="#i-activity" /></svg></span><div><b>{{ selectedAudio.filename }}</b><small>{{ fmtSize(selectedAudio.size) }} · 源文件</small></div><span class="jx-pill-green">已选择</span></div>
        </section>
        <section class="jx-tool-block">
          <div class="jx-tool-block-head"><span class="jx-tool-step">02</span><div><h3>处理模式</h3><p>当前：{{ currentMode.label }} · {{ currentMode.desc }}</p></div></div>
          <div class="jx-mode-grid"><button v-for="m in modes" :key="m.id" type="button" class="jx-tool-mode" :class="{ 'is-active': mode === m.id }" :disabled="running" @click="mode = m.id"><svg class="jx-ic"><use :href="`#i-${m.icon}`" /></svg><span><b>{{ m.label }}</b><small>{{ m.desc }}</small></span></button></div>
        </section>
        <section class="jx-tool-block is-params">
          <div class="jx-tool-block-head"><span class="jx-tool-step">03</span><div><h3>{{ currentMode.label }}参数</h3><p>只显示当前模式真正生效的选项</p></div></div>
          <div v-if="showBasics" class="jx-field-grid two">
            <label v-if="mode==='composite' || mode==='trim'" class="jx-field"><span>开始时间（秒）</span><input v-model="startTime" class="jx-number-input" type="number" min="0" step="0.1" placeholder="0" :disabled="running"></label>
            <label v-if="mode==='composite' || mode==='trim'" class="jx-field"><span>结束时间（秒） <em>留空到结尾</em></span><input v-model="endTime" class="jx-number-input" type="number" min="0" step="0.1" placeholder="如 90 或留空" :disabled="running"></label>
            <label v-if="mode==='composite' || mode==='volume'" class="jx-field"><span>音量调节（dB） <em>-30 ~ +30</em></span><input v-model.number="volumeDb" class="jx-number-input" type="number" min="-30" max="30" step="0.5" :disabled="running"></label>
            <label v-if="mode==='composite' || mode==='fade'" class="jx-field"><span>淡入（秒）</span><input v-model.number="fadeIn" class="jx-number-input" type="number" min="0" max="30" step="0.1" :disabled="running"></label>
            <label v-if="mode==='composite' || mode==='fade'" class="jx-field"><span>淡出（秒）</span><input v-model.number="fadeOut" class="jx-number-input" type="number" min="0" max="30" step="0.1" :disabled="running"></label>
            <label v-if="mode==='composite' || mode==='volume'" class="jx-check-line"><input v-model="normalize" type="checkbox" :disabled="running"><span>响度标准化 <small>EBU R128 · -16 LUFS</small></span></label>
          </div>
          <div v-else-if="mode==='silence_remove'" class="jx-param-one"><label class="jx-field"><span>静音判定阈值 <em>{{ silenceDb }} dB</em></span><input v-model.number="silenceDb" type="range" min="-60" max="-20" step="1" class="jx-range" :disabled="running"></label><p class="jx-param-tip">低于该响度的停顿会被移除，保留约 0.22 秒自然衔接；适合口播、课程、访谈录音。</p></div>
          <div v-else-if="mode==='pitch_tempo'" class="jx-param-one">
            <label class="jx-field"><span>音调偏移 <em>{{ pitch > 0 ? '+' : '' }}{{ pitch }} 半音</em></span><input v-model.number="pitch" type="range" min="-12" max="12" step="1" class="jx-range" :disabled="running"></label>
            <label class="jx-field"><span>速度倍率 <em>{{ Number(tempo).toFixed(2) }}×</em></span><input v-model.number="tempo" type="range" min="0.5" max="2" step="0.05" class="jx-range" :disabled="running"></label><p class="jx-param-tip">Rubber Band 高质量时间拉伸：变调不改变时长，变速尽量保持音高。</p>
          </div>
          <div v-else-if="mode==='effects'" class="jx-effect-grid"><button v-for="fx in effects" :key="fx.id" type="button" class="jx-effect-option" :class="{ 'is-active': effect === fx.id }" :disabled="running" @click="effect = fx.id"><b>{{ fx.name }}</b><small>{{ fx.desc }}</small></button></div>
          <div v-else-if="mode==='denoise'" class="jx-param-one"><label class="jx-field"><span>降噪强度 <em>{{ denoise }} dB</em></span><input v-model.number="denoise" type="range" min="1" max="40" step="1" class="jx-range" :disabled="running"></label><p class="jx-param-tip">FFmpeg afftdn 频域自适应降噪 + 55Hz 低切。建议人声从 12–24 dB 起试，过高可能损失齿音细节。</p></div>
          <div v-else-if="mode==='smart_split'" class="jx-param-one">
            <label class="jx-field"><span>静音检测灵敏度 top_db <em>{{ topDb }} dB</em></span><input v-model.number="topDb" type="range" min="20" max="60" step="1" class="jx-range" :disabled="running"></label>
            <label class="jx-field"><span>最短片段（秒） <em>{{ minSeg }} s</em></span><input v-model.number="minSeg" type="range" min="0.2" max="5" step="0.1" class="jx-range" :disabled="running"></label><p class="jx-param-tip">librosa 能量分割：自动跳过停顿，把连续语音或乐句导出为多个独立文件。</p>
          </div>
          <div v-else-if="mode==='trim'" class="jx-param-tip">只截取「开始时间」到「结束时间」之间的音频，重新编码输出。</div>
        </section>
        <section class="jx-tool-block">
          <div class="jx-tool-block-head"><span class="jx-tool-step">04</span><div><h3>输出设置</h3><p>所有文件自动保存到本地 output/audio</p></div></div>
          <div class="jx-format-row"><div class="jx-radio-chips"><button v-for="f in (['mp3','wav','ogg','flac'] as const)" :key="f" type="button" class="jx-chip" :class="{ 'is-active': format === f }" :disabled="running" @click="format = f">{{ f.toUpperCase() }}</button></div><label v-if="format==='mp3'" class="jx-bitrate"><span>MP3 比特率</span><select v-model="bitrate" class="jx-select is-small" :disabled="running"><option>128k</option><option>192k</option><option>256k</option><option>320k</option></select></label></div>
        </section>
        <div class="jx-tool-actions"><button type="button" class="jx-module-primary" :disabled="running || !selectedAudioId" @click="start"><svg v-if="!running" class="jx-ic"><use href="#i-sparkles" /></svg><svg v-else class="jx-ic jx-spin-ic"><use href="#i-loader" /></svg>{{ running ? `${job?.stage || '处理中'} · ${Math.round(progress)}%` : '处理并加入队列' }}</button><button v-if="running" type="button" class="jx-btn-outline" :disabled="cancelRequested" @click="cancel">取消</button></div>
        <p v-if="error" class="jx-error-box"><svg class="jx-ic"><use href="#i-info" /></svg>{{ error }}</p>
      </aside></Teleport>

      <section class="jx-tool-stage is-audiotools-stage">
        <div v-if="running" class="jx-tool-progress is-compact">
          <div class="jx-tool-orb is-violet"><span class="jx-wave-bars"><i></i><i></i><i></i><i></i><i></i><i></i><i></i></span></div>
          <span class="jx-eyebrow">PROCESSING WITH {{ currentMode.label.toUpperCase() }}</span><h3>{{ job?.stage }}</h3><p>{{ job?.message }}</p><div class="jx-progress-long"><i :style="{ width: `${Math.max(5, progress)}%` }"></i></div><b class="jx-progress-num">{{ Math.round(progress) }}%</b>
        </div>
        <div v-else-if="result" class="jx-result-enter">
          <div class="jx-result-head"><div><span class="jx-eyebrow">AUDIO PROCESS COMPLETE</span><h3>{{ modes.find(m => m.id === result?.mode)?.label }} · {{ result.title }}</h3><p>{{ result.engine }} · 输入 {{ result.input_duration.toFixed(2) }}s<span v-if="result.output_duration"> → 输出 {{ result.output_duration.toFixed(2) }}s</span> · 实际耗时 {{ result.elapsed_seconds.toFixed(2) }} 秒</p></div><span class="jx-pill-green"><svg class="jx-ic"><use href="#i-check" /></svg>处理完成 · {{ result.outputs.length }} 个文件</span></div>
          <div v-if="result.removed_silence_seconds !== null && result.removed_silence_seconds !== undefined" class="jx-stat-strip"><div><span>移除静音</span><b>{{ result.removed_silence_seconds.toFixed(2) }} 秒</b></div><div><span>原始时长</span><b>{{ result.input_duration.toFixed(2) }} 秒</b></div><div><span>处理后</span><b>{{ (result.output_duration || 0).toFixed(2) }} 秒</b></div><div><span>输出格式</span><b>{{ result.output_format.toUpperCase() }}</b></div></div>
          <article class="jx-player-result"><div class="jx-player-art"><span class="jx-vinyl-disc"></span><span class="jx-player-art-icon"><svg class="jx-ic"><use href="#i-music" /></svg></span></div><div class="jx-player-main"><span class="jx-eyebrow">OUTPUT · 01</span><h4>{{ result.outputs[0].filename }}</h4><p>{{ fmtSize(result.outputs[0].size) }} · {{ fmtDur(result.outputs[0].duration) }} · {{ result.output_format.toUpperCase() }}<template v-if="result.output_format==='mp3'"> · {{ bitrate }}</template></p><audio class="jx-audio-native is-large" controls preload="metadata" :src="result.outputs[0].url"></audio></div><a class="jx-download-primary" :href="result.outputs[0].url" :download="result.outputs[0].filename"><svg class="jx-ic"><use href="#i-download" /></svg>下载输出</a></article>
          <div v-if="result.outputs.length > 1" class="jx-output-list"><h4><svg class="jx-ic"><use href="#i-cut" /></svg>智能分割输出 · {{ result.outputs.length }} 段</h4><div v-for="(out, i) in result.outputs" :key="out.filename" class="jx-output-row"><span class="jx-segment-index">{{ String(i + 1).padStart(2, '0') }}</span><div class="jx-segment-main"><b>{{ out.filename }}</b><small>{{ fmtSize(out.size) }} · {{ fmtDur(out.duration) }}</small></div><audio class="jx-audio-mini is-wide" controls preload="none" :src="out.url"></audio><a class="jx-download-btn" :href="out.url" :download="out.filename"><svg class="jx-ic"><use href="#i-download" /></svg></a></div></div>
          <div class="jx-filter-report"><div><h4><svg class="jx-ic"><use href="#i-sliders" /></svg>实际应用的滤镜链</h4><div class="jx-filter-chips"><span v-for="f in result.applied_filters" :key="f">{{ f }}</span></div></div><pre class="jx-log-box">{{ result.log.join('\n') }}</pre></div>
        </div>
        <div v-else class="jx-tool-empty">
          <div class="jx-empty-eq"><i v-for="n in 24" :key="n" :style="{ height: `${18 + ((n * 17) % 61)}%` }"></i></div>
          <span class="jx-eyebrow">LOCAL AUDIO WORKSHOP</span><h3>九种真实音频处理，一站完成</h3><p>左侧选择音频、模式和参数，再点击「处理并加入队列」。<br>右侧显示处理进度、最终音频播放器、实际 FFmpeg 滤镜链与完整处理日志。</p>
          <div class="jx-flow-steps"><span><i>1</i>选择音频</span><b>→</b><span><i>2</i>选模式调参数</span><b>→</b><span><i>3</i>处理并加入队列</span></div>
        </div>
      </section>
    </div>
    <footer class="ref-module-bottom" aria-label="音频处理状态">
      <span class="sb-item">处理模式 <b>{{ currentMode.label }}</b></span><i class="sb-sep"></i>
      <span class="sb-item">输出格式 <b>{{ format.toUpperCase() }}</b></span><i class="sb-sep"></i>
      <span class="sb-item">编码参数 <b>{{ format === 'mp3' ? bitrate : format === 'ogg' ? 'Vorbis' : '无损 PCM' }}</b></span><i class="sb-sep"></i>
      <span class="sb-item">输出结果 <b>{{ result ? `${result.outputs.length} 个文件 · ${fmtDur(result.outputs[0]?.duration)}` : '等待处理' }}</b></span><i class="sb-sep"></i>
      <span class="sb-item">引擎 <b>FFmpeg · DSP</b></span>
      <JxVramMeter />
      <JxTaskProgress :job="job" :progress="progress" />
      <span class="sb-state" :class="{ 'is-running': running }"><i></i><span>{{ running ? `${job?.stage || 'FFmpeg 正在处理'} · ${Math.round(progress)}%` : result ? `处理完成 · ${currentMode.label}` : '就绪 · 等待处理' }}</span></span>
    </footer>
  </main>
  <JxDirectoryBrowser v-model="audioDirOpen" kind="audio" @selected="onAudioDirectorySelected" />
</template>
