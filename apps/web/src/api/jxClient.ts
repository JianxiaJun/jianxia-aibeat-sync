export type DetectMode = 'beat' | 'strong'
export type CreateMode = 'image' | 'video' | 'mixed'
export type AspectName = 'portrait' | 'landscape' | 'square'
export type TransitionName = 'none' | 'random' | 'fade' | 'slideleft' | 'slideright' | 'slideup' | 'zoom' | 'dissolve' | 'blur'
  | 'wipeleft' | 'wiperight' | 'wipeup' | 'wipedown'
  | 'smoothleft' | 'smoothright' | 'smoothup' | 'smoothdown'
  | 'circleopen' | 'circleclose' | 'radial' | 'pixelize' | 'fadewhite' | 'fadeblack' | 'distance' | 'fadegrays'
export type LutName = 'none' | 'cinema' | 'warm' | 'neon' | 'forest' | 'random'
  | 'ice' | 'blackgold' | 'sakura' | 'sunset' | 'midnight' | 'lime' | 'vintage' | 'mono'
export type LightFxMode = 'off' | 'breath' | 'ambient' | 'sweep' | 'border' | 'full'
export type LightFxDirection = 'auto' | 'down' | 'up' | 'right' | 'left'
export type SortName = 'random' | 'name'
export type BeatPreset = 'classic' | 'strong' | 'pulse' | 'soft' | 'custom'
export type RhythmMode = 'strength' | 'pulse'
export type PulseTransitionMode = 'hard' | 'accent' | 'light' | 'full' | 'fixed'

export interface HealthInfo {
  status: string
  brand: string
  version: string
  engine: string
  device: string
  device_name?: string
  device_requested?: string
  cuda_available?: boolean
  cuda_runtime?: string | null
  compute_capability?: string | null
  vram_total_mb?: number | null
  vram_free_mb?: number | null
  fallback?: boolean
  fallback_reason?: string | null
  device_events?: { event: string; component: string; detail: string; at: number; from?: string }[]
  torch: string | null
  ffmpeg: { available: boolean; ready: boolean; version: string | null }
  beat_model: { name: string; engine: string; present: boolean; ready: boolean; warming: boolean; fallback: string; error: string | null; device?: string | null; warmup_ms?: number | null }
  vocal_model?: { name: string; ready: boolean; warmup_done: boolean; device: string | null; warmup_ms: number | null; error: string | null }
  limits: { max_clips: number; max_pulse_shots?: number; max_upload_mb: number }
  features: string[]
  demo_ready: boolean
}

export interface AudioAsset {
  id: string
  kind: 'audio'
  filename: string
  size: number
  duration?: number | null
}

export interface MediaAsset {
  id: string
  kind: 'image' | 'video'
  filename: string
  size: number
  duration?: number | null
  source?: 'upload' | 'local' | 'demo'
}

export interface UploadMediaResponse {
  items: MediaAsset[]
  rejected: { filename: string; reason: string }[]
}

export interface BeatPoint {
  t: number
  strength: number
  downbeat: boolean
}

export interface AnalysisResult {
  audio_id: string
  filename: string
  duration: number
  sample_rate: number
  bpm: number
  beat_count: number
  downbeat_count: number
  engine: string
  mode: DetectMode
  peaks: number[]
  beats: BeatPoint[]
  suggested_threshold: number
  analyzed_ms: number
  warning?: string | null
  device_used?: string | null
  device_name?: string | null
  fallback_reason?: string | null
  inference_ms?: number | null
}

export interface RenderRequest {
  audio_id: string
  media_ids: string[]
  mode: CreateMode
  aspect: AspectName
  fps: number
  transition: TransitionName
  transition_duration: number
  threshold: number
  beat_offset: number
  lut: LutName
  sort: SortName
  detect_mode: DetectMode
  seed?: number | null
  beat_preset?: BeatPreset
  rhythm_mode?: RhythmMode
  pulse_step?: number
  pulse_transition_mode?: PulseTransitionMode | null
  fx_mode?: LightFxMode
  fx_intensity?: number
  fx_direction?: LightFxDirection
  batch_id?: string | null
  batch_name?: string | null
  batch_index?: number | null
  task_title?: string | null
}

export interface PlannedTransition {
  boundary_index: number
  at: number
  requested: string
  effect: string
  duration: number
}

export interface RenderResult {
  job_id: string
  filename: string
  video_url: string
  duration: number
  audio_duration: number
  width: number
  height: number
  fps: number
  video_codec: string
  audio_codec: string
  size_bytes: number
  render_seconds: number
  bpm: number
  analysis_engine: string
  mode: CreateMode
  media_kinds?: string[]
  aspect: AspectName
  lut: LutName
  transition_requested: string
  cuts_requested: number
  cuts_used: number
  segments: number
  timeline: {
    boundaries: number[]
    transitions: PlannedTransition[]
    limited?: boolean
  }
  media_used: string[]
  limited: boolean
  fx?: {
    mode: LightFxMode
    mode_label: string
    intensity: number
    direction: LightFxDirection
    direction_label?: string
    palette?: string
    bpm?: number | null
    period_seconds?: number
    bloom?: boolean
    ambient?: boolean
    sweep?: boolean
    border?: boolean
    burned_in?: boolean
    fx_render_seconds?: number
  }
  render_core_seconds?: number
  seed: number
  beat_preset?: BeatPreset
  rhythm_mode?: RhythmMode
  pulse_step?: number | null
  render_strategy?: string
  hard_cut?: boolean
  chunks_rendered?: number
  pulse_transition_mode?: PulseTransitionMode | null
  xfade_count?: number
}

export interface JobView {
  id: string
  kind: string
  status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled'
  progress: number
  stage: string
  message: string
  created_at: number
  updated_at: number
  result: RenderResult | null
  error: string | null
  batch_id?: string | null
  batch_name?: string | null
  batch_index?: number | null
  task_title?: string | null
  queue_position?: number
  output_missing?: boolean
}

export interface DemoSession {
  audio: AudioAsset
  media: MediaAsset[]
  demo: boolean
}

export interface LibraryAsset {
  id: string
  kind: 'audio' | 'image' | 'video'
  filename: string
  size: number
  duration?: number | null
  source?: string
  created_at?: number
}

export interface LibraryItem extends LibraryAsset {
  kind: 'audio' | 'video' | 'image'; path: string; relative_path: string; folder: string; root_id: string; root_name: string; managed: boolean
}
export interface LibraryExternal { id: string; name: string; path: string; enabled: boolean; recursive: boolean; readonly: boolean }
export interface LibraryConfig { root: string; categories: Record<'video' | 'audio' | 'image', string>; external: LibraryExternal[]; auto_refresh: boolean }
export interface LibraryScan { at: number; total: number; counts: Record<'video' | 'audio' | 'image', number>; errors: string[]; config: LibraryConfig; items: LibraryItem[] }
export interface AudioFileOut {
  filename: string
  url: string
  size: number
  duration?: number | null
}

export interface VocalSeparateRequest {
  audio_id: string
  split_seconds: number
  output_format?: 'wav' | 'flac' | 'mp3'
  bitrate?: number
  batch_id?: string | null
  batch_name?: string | null
  batch_index?: number | null
  task_title?: string | null
}

export interface VocalSegmentOut {
  index: number
  start: number
  end: number
  vocals: AudioFileOut
  accompaniment: AudioFileOut
}

export interface VocalSeparateResult {
  job_id: string
  title: string
  duration: number
  vocals: AudioFileOut
  accompaniment: AudioFileOut
  split_seconds: number
  segments: VocalSegmentOut[]
  engine: string
  elapsed_seconds: number
  output_format?: string
  bitrate?: number | null
  directory: string
  device_used?: string | null
  device_name?: string | null
  fallback_reason?: string | null
  inference_ms?: number | null
}

export type AudioToolMode = 'composite' | 'trim' | 'volume' | 'fade' | 'silence_remove' | 'pitch_tempo' | 'effects' | 'denoise' | 'smart_split'
export type AudioOutFormat = 'mp3' | 'wav' | 'ogg' | 'flac'

export interface AudioProcessRequest {
  audio_id: string
  mode: AudioToolMode
  start_time?: number | null
  end_time?: number | null
  volume_db?: number
  normalize?: boolean
  fade_in?: number
  fade_out?: number
  pitch_semitones?: number
  tempo?: number
  effect?: 'reverb' | 'echo' | 'chorus' | 'warm'
  denoise_strength?: number
  silence_db?: number
  split_top_db?: number
  min_segment_seconds?: number
  output_format?: AudioOutFormat
  mp3_bitrate?: '128k' | '192k' | '256k' | '320k'
  batch_id?: string | null
  batch_name?: string | null
  batch_index?: number | null
  task_title?: string | null
}

export interface AudioProcessResult {
  job_id: string
  mode: AudioToolMode
  title: string
  engine: string
  output_format: AudioOutFormat
  outputs: AudioFileOut[]
  elapsed_seconds: number
  applied_filters: string[]
  input_duration: number
  output_duration?: number | null
  removed_silence_seconds?: number | null
  log: string[]
}

export interface SceneSplitRequest {
  video_ids: string[]
  threshold: number
  min_scene_frames: number
  reencode: boolean
  batch_id?: string | null
  batch_name?: string | null
  batch_index?: number | null
  task_title?: string | null
}

export interface SceneClipOut {
  index: number
  filename: string
  url: string
  size: number
  start: number
  end: number
  duration: number
  start_frame: number
  end_frame: number
}

export interface SceneVideoResult {
  video_id: string
  filename: string
  source_duration: number
  width?: number | null
  height?: number | null
  fps?: number | null
  scenes: SceneClipOut[]
}

export interface SceneSplitResult {
  job_id: string
  detector: string
  threshold: number
  min_scene_frames: number
  min_scene_seconds: number
  reencoded: boolean
  inputs: SceneVideoResult[]
  total_clips: number
  elapsed_seconds: number
}

export type ReframeLayout = 'pad_black' | 'blur' | 'triptych' | 'crop_fill' | 'split_screen'
export type ReframeTrackingMode = 'static' | 'keyframes' | 'auto'
export interface ReframeCropKeyframe { t: number; x: number; y: number; width: number; height: number }
export interface ReframeRequest {
  video_id: string
  target_width: number
  target_height: number
  layout: ReframeLayout
  background_color?: string
  blur_sigma?: number
  background_dim?: number
  background_saturation?: number
  triptych_gap?: number
  crop_x?: number | null
  crop_y?: number | null
  crop_width?: number | null
  crop_height?: number | null
  tracking_mode?: ReframeTrackingMode
  crop_keyframes?: ReframeCropKeyframe[]
  video_ids?: string[]
  batch_id?: string | null
  batch_name?: string | null
  batch_index?: number | null
  task_title?: string | null
}
export interface ReframeMeta {
  video_id: string
  filename: string
  width: number
  height: number
  duration: number
  fps: number
  fps_rate: string
  rotation: number
  video_codec: string
  audio_codec?: string | null
  has_audio: boolean
  size_bytes: number
}
export interface TemplateRenderRequest {
  template_id?: string
  audio_id: string
  media_ids: string[]
  lut?: LutName
  fx_mode?: LightFxMode
  fx_intensity?: number
  fx_direction?: LightFxDirection
  duration_frames?: number[]
  slot_assignments?: Record<number, string>
  fill_strategy?: 'sequential' | 'sequential_unique' | 'random' | 'random_unique'
  slot_starts?: Record<number, number>
  audio_start_seconds?: number
  slot_motions?: Record<number, string>
  slot_transitions?: Record<number, string>
  slot_transition_frames?: Record<number, number>
  slot_motion_strength?: Record<number, number>
  slot_motion_easing?: Record<number, string>
  batch_id?: string | null
  batch_name?: string | null
  batch_index?: number | null
  task_title?: string | null
}
export interface ReframeResult {
  kind: 'reframe'
  filename: string
  video_url: string
  asset_id: string
  size_bytes: number
  duration: number
  elapsed_seconds: number
  width: number
  height: number
  fps: number
  video_codec: string
  audio_codec?: string | null
  source_video_id: string
  source_filename: string
  source_width: number
  source_height: number
  source_duration: number
  layout: ReframeLayout
  layout_label: string
  target_width: number
  target_height: number
  background_color: string
  blur_sigma?: number | null
  background_dim?: number | null
  background_saturation?: number | null
  triptych_axis?: 'columns' | 'rows' | null
  copy_width?: number | null
  copy_height?: number | null
  copy_widths?: number[] | null
  copy_heights?: number[] | null
  positions?: number[][] | null
  gap?: number | null
  seamless?: boolean
  tracking_mode?: ReframeTrackingMode
  tracking_samples?: number
  tracking_path?: (ReframeCropKeyframe & { source?: string })[]
  split_videos?: string[]
  split_axis?: 'columns' | 'rows'
  split_duration?: number
  cell_widths?: number[]
  cell_heights?: number[]
  crop_pixels?: { x: number; y: number; width: number; height: number } | null
  crop_normalized?: { x: number; y: number; width: number; height: number } | null
}
export class JxApiError extends Error {
  status: number
  constructor(message: string, status = 0) {
    super(message)
    this.name = 'JxApiError'
    this.status = status
  }
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, init)
  } catch {
    throw new JxApiError('连接不到本地引擎，请确认 run.ps1 或后端服务正在运行', 0)
  }
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`
    try {
      const body = await response.json()
      if (typeof body?.detail === 'string') detail = body.detail
      else if (Array.isArray(body?.detail)) detail = body.detail.map((d: { msg?: string }) => d.msg || '参数错误').join('；')
    } catch {
      // Keep HTTP status text when the body is not JSON.
    }
    throw new JxApiError(detail, response.status)
  }
  return (await response.json()) as T
}

export const jxApi = {
  health: () => request<HealthInfo>('/api/v1/health'),
  demoSession: () => request<DemoSession>('/api/v1/demo/session'),
  uploadAudio: (file: File) => {
    const body = new FormData()
    body.append('file', file, file.name)
    return request<AudioAsset>('/api/v1/assets/audio?transient=true', { method: 'POST', body })
  },
  uploadMedia: (files: File[]) => {
    const body = new FormData()
    for (const file of files) body.append('files', file, file.name)
    return request<UploadMediaResponse>('/api/v1/assets/media?transient=true', { method: 'POST', body })
  },
  scanFolder: (path: string) => request<UploadMediaResponse>('/api/v1/assets/scan', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ path }),
  }),
  browseDirectory: (path: string | null, kind: 'image'|'video'|'audio'|'mixed') => request<any>(`/api/v1/system/browse-directory?kind=${encodeURIComponent(kind)}${path ? `&path=${encodeURIComponent(path)}` : ''}`),
  scanAudioDirectory: (path: string) => request<{items:AudioAsset[];count:number}>('/api/v1/assets/scan-audio', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ path }),
  }),
  analyze: (audioId: string, mode: DetectMode) => request<AnalysisResult>('/api/v1/analyze', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ audio_id: audioId, mode }),
  }),
  createRender: (payload: RenderRequest) => request<JobView>('/api/v1/render', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  }),
  createRenderBatch: (tasks: RenderRequest[]) => request<{ items: JobView[] }>('/api/v1/render/batch', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ tasks }),
  }),
  getJob: (jobId: string) => request<JobView>(`/api/v1/jobs/${encodeURIComponent(jobId)}`),
  getJobs: (limit = 20) => request<{ items: JobView[] }>(`/api/v1/jobs?limit=${limit}`),
  getJobQueue: () => request<{ items: JobView[] }>('/api/v1/jobs/queue'),
  deleteJobs: (jobIds: string[]) => request<{ deleted: string[]; skipped: string[] }>('/api/v1/jobs/delete', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ job_ids: jobIds }),
  }),
  cancelJob: (jobId: string) => request<JobView>(`/api/v1/jobs/${encodeURIComponent(jobId)}/cancel`, { method: 'POST' }),
  retryRenderJob: (jobId: string) => request<JobView>(`/api/v1/jobs/${encodeURIComponent(jobId)}/retry`, { method: 'POST' }),
  listAssets: (kind?: 'audio' | 'image' | 'video') => request<{ items: LibraryAsset[] }>(`/api/v1/assets${kind ? `?kind=${kind}` : ''}`),
  separateVocals: (payload: VocalSeparateRequest) => request<JobView>('/api/v1/vocal/separate', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  }),
  processAudio: (payload: AudioProcessRequest) => request<JobView>('/api/v1/audio/process', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  }),
  splitScenes: (payload: SceneSplitRequest) => request<JobView>('/api/v1/video/scene-split', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  }),
  reframeMeta: (videoId: string) => request<ReframeMeta>(`/api/v1/reframe/meta/${encodeURIComponent(videoId)}`),
  processReframe: (payload: ReframeRequest) => request<JobView>('/api/v1/reframe/process', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  }),
  renderTemplate: (payload: TemplateRenderRequest) => request<JobView>('/api/v1/templates/render', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  }),
  importTemplateVideo: (videoId: string) => request<{template:any;slots:any[]}>('/api/v1/templates/import', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({video_id: videoId}),
  }),
  getTemplates: () => request<{items:any[]}>('/api/v1/templates'),
  importTemplateDescriptor: (data:any) => request<any>('/api/v1/templates/import-descriptor', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}),
  copyTemplate: (id:string) => request<any>(`/api/v1/templates/${encodeURIComponent(id)}/copy`, {method:'POST'}),
  saveTemplate: (payload:{name:string;frames:number[];slot_motions:Record<number,string>;slot_transitions:Record<number,string>;slot_transition_frames?:Record<number,number>;slot_motion_strength?:Record<number,number>;slot_motion_easing?:Record<number,string>;cover_asset_id?:string|null}) => request<any>('/api/v1/templates/save', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload) }),
  renameTemplate: (id:string,name:string) => request<any>(`/api/v1/templates/${encodeURIComponent(id)}/rename`, { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({name}) }),
  deleteTemplate: (id:string) => request<any>(`/api/v1/templates/${encodeURIComponent(id)}`, { method:'DELETE' }),
  libraryConfig: () => request<LibraryConfig>('/api/v1/library/config'),
  updateLibraryConfig: (payload:{root?:string;auto_refresh?:boolean}) => request<LibraryConfig>('/api/v1/library/config',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}),
  libraryItems: () => request<LibraryScan>('/api/v1/library/items'),
  scanLibrary: () => request<LibraryScan>('/api/v1/library/scan',{method:'POST'}),
  addLibraryExternal: (payload:{name:string;path:string;recursive?:boolean}) => request<LibraryExternal>('/api/v1/library/external',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}),
  updateLibraryExternal: (id:string,payload:{name?:string;enabled?:boolean;recursive?:boolean}) => request<LibraryExternal>(`/api/v1/library/external/${encodeURIComponent(id)}`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}),
  removeLibraryExternal: (id:string) => request<any>(`/api/v1/library/external/${encodeURIComponent(id)}`,{method:'DELETE'}),
  uploadLibraryFiles: (files:File[]) => { const fd=new FormData(); for(const f of files)fd.append('files',f,f.name); return request<{imported:any[];rejected:any[]}>('/api/v1/library/upload',{method:'POST',body:fd}) },
  openLibraryFolder: (which:string) => request<any>('/api/v1/library/open',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({which})}),
  storageUsage: () => request<Record<string,{bytes:number;files:number;path:string}>>('/api/v1/system/storage'),
  cleanupStorage: (target:'thumbnails'|'jobs-work') => request<{ok:boolean;freed_bytes:number}>('/api/v1/system/cleanup',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({target})}),
  exportDiagnostics: () => request<{ok:boolean;path:string;size:number}>('/api/v1/system/diagnostics/export',{method:'POST'}),
}
