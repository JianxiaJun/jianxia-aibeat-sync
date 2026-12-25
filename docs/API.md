# Local Engine API · v0.3.0 · /api/v1

Base URL in production: `http://127.0.0.1:8765`. Interactive OpenAPI docs are at `/docs` while the engine runs.

| Method | Path | Body / response |
|---|---|---|
| GET | `/health` | Runtime, model state, FFmpeg, limits, features |
| GET | `/luts` | Built-in LUT catalogue |
| POST | `/assets/audio` | multipart `file` → `AudioAsset`; `.mp3/.wav/.m4a/.flac/.ogg/.aac`, max 800 MB |
| POST | `/assets/media` | multipart `files[]` → accepted `MediaAsset[]` + rejected reasons |
| POST | `/assets/scan` | `{path}` local directory → registered image/video assets (top level, hides dotfiles and `output_*`) |
| GET | `/demo/session` | Original demo audio + 6 images + 2 motion clips |
| POST | `/analyze` | `{audio_id, mode:"beat"\|"strong"}` → `AnalysisResult` with beats/peaks/engine |
| POST | `/render` | `RenderRequest` → queued/running `JobView` |
| GET | `/jobs/{id}` | Poll `JobView`; result includes `video_url`, dimensions, codecs, timeline plan |
| POST | `/jobs/{id}/cancel` | Cooperative cancel while `queued`/`running`; 409 when already finished; final status `cancelled` |
| GET | `/jobs?limit=12` | Recent jobs |
| POST | `/system/open-outputs` | Open engine-owned `data/outputs` in Explorer/Finder |
| GET | `/assets?kind=audio\|image\|video` | Persisted shared asset library |
| POST | `/vocal/separate` | `{audio_id, split_seconds}` → JobView; result vocals/no_vocals/segments (Demucs htdemucs) |
| POST | `/audio/process` | AudioProcessRequest → JobView; result outputs/filter log (nine modes) |
| POST | `/video/scene-split` | SceneSplitRequest → JobView; result inputs[].scenes[] real MP4 clips |

## Rhythm presets (v0.3.1)

`POST /render` extends `RenderRequest` with backward-compatible optional fields:

- `beat_preset: "classic" | "strong" | "pulse" | "soft" | "custom"` — provenance for UI/history.
- `rhythm_mode: "strength" | "pulse"` — default `strength` keeps legacy threshold selection.
- `pulse_step: 1..4` — fundamental beat stride; `1` every beat, `2` every second beat.
- `transition` additionally accepts `"none"` for frame-accurate hard cuts.
- `sort` additionally accepts `"queue"` (API-only) to preserve exact caller-provided media order; UI uses `name` / `random`.

For a dense hard-cut pulse render send `rhythm_mode:"pulse", pulse_step:1, transition:"none", sort:"name"`. Pulse planning uses BPM + strength-weighted phase from the same Beat This analysis; it is limited to `health.limits.max_pulse_shots` (default 720). The result adds `beat_preset`, `rhythm_mode`, `pulse_step`, `render_strategy:"hard_cut_chunked"`, `hard_cut:true`, `chunks_rendered`; every timeline transition has `effect:"none",duration:0`.

`GET /health` now reports `limits.max_pulse_shots` and features `rhythm_presets`, `continuous_pulse`, `hard_cut`, `chunked_dense_render`.

### Inference device telemetry (v0.3.3)

`GET /health` adds `device` (`cuda`/`cpu` active backend), `device_name`, `device_requested` (`auto` default), `cuda_available`, `cuda_runtime`, `compute_capability`, `vram_total_mb`, `vram_free_mb`, `fallback`, `fallback_reason`, `device_events`. `beat_model` adds `device`, `warmup_ms`; `vocal_model` reports `{ready,warmup_done,device,warmup_ms,error}`. Features add `gpu_inference`, `automatic_cpu_fallback`, `torch_cuda`.

`POST /analyze` `AnalysisResult` and vocal job results add optional `device_used`, `device_name`, `fallback_reason`, `inference_ms`. A CUDA OOM/runtime error produces a completed result with `device_used:"cpu"` and fallback reason when the CPU retry succeeds; ordinary validation/code errors are not downgraded.

### Pulse transition textures (v0.3.2)

`RenderRequest.pulse_transition_mode?: "hard" | "accent" | "light" | "full" | "fixed" | null`.
For pulse mode, `null` keeps legacy behaviour (`none`→hard, specific xfade→fixed all, `random`→full random).

- `hard`: every boundary effect none / duration 0.
- `accent`: deterministic seeded random subset of 25% boundaries gets a random xfade, rest hard.
- `light`: seeded 50% random subset, rest hard.
- `full`: every boundary gets random xfade.
- `fixed`: every boundary uses `transition` (fade/slideleft/slideright/slideup/zoom/dissolve/blur).

`transition_duration` (0.03–0.25) sets xfade length; UI offers .05/.07/.09 for pulse, each boundary clamped to safe incoming*.48 / outgoing*.62. Planned transition entries have `duration:0,effect:"none"` for hard joins. `timeline.pulse_transition_mode` reports resolved texture. Result adds same field plus `xfade_count`; render strategies are `hard_cut_chunked`, `pulse_mixed_chunked`, or legacy `xfade`.

## RenderRequest

```json
{
  "audio_id": "demo_luori_track",
  "media_ids": ["loc_..."],
  "mode": "image",
  "aspect": "portrait",
  "fps": 30,
  "transition": "random",
  "transition_duration": 0.09,
  "threshold": 0.51,
  "beat_offset": 0.0,
  "lut": "cinema",
  "sort": "random",
  "detect_mode": "beat",
  "seed": null
}
```

- Aspects: `portrait` 1080×1920, `landscape` 1920×1080, `square` 1280×1280.
- Transitions: `random, fade, slideleft, slideright, slideup, zoom, dissolve, blur`.
- LUTs: `none, cinema, warm, neon, forest`.
- Jobs: `queued → running → succeeded | failed | cancelled`. Progress is stage-aware, `result.video_url` is served from `/outputs/…`. Cancellation removes partial output and the task work directory; cancelled/failed jobs remain visible in `/jobs` history.
- Errors are JSON `{ "detail": "中文可操作提示" }`; invalid audio extension 415, decode/no beats 422, missing asset 404.

## JobView (v0.2.0)

```json
{
  "id": "job_cf5c85e955ba",
  "kind": "render",
  "status": "cancelled",
  "progress": 15.76,
  "stage": "已取消",
  "message": "渲染已取消，FFmpeg 已停止并清理临时文件",
  "result": null,
  "error": null
}
```

Succeeded jobs retain the full `RenderResult` (video URL, dimensions, codec, segments, timeline plan, media used, render seconds) in persisted JSON, which powers the v0.2 history drawer. Security model: the engine binds localhost only; Electron keeps `contextIsolation` on, `nodeIntegration` off, and exposes only whitelisted preload methods. `POST /system/open-outputs` and Electron's `jx:shell:open-outputs` only ever reveal the engine-owned outputs directory.
