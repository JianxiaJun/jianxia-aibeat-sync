from __future__ import annotations

import os
import mimetypes
import shutil
import uuid
import time as time_module
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Any


def _directory_size(path: Path) -> tuple[int, int]:
    total = 0; count = 0
    if path.exists():
        for item in path.rglob("*"):
            try:
                if item.is_file(): total += item.stat().st_size; count += 1
            except OSError: pass
    return total, count

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from ... import __version__
from ...assets import AUDIO_EXTS, AssetStore, media_kind_for_suffix
from ...audio.beat_analyzer import AnalysisError, BeatAnalyzer
from ...jobs.manager import JobManager
from ...render.video_renderer import VideoRenderer
from ...render.video_renderer import RenderError
from ...schemas.api import (
    AnalysisResult, AnalyzeRequest, AudioAsset, DemoSessionResponse, JobDeleteRequest, JobView,
    MediaAsset, RenderBatchRequest, RenderRequest, ScanRequest, UploadMediaResponse,
)
from ...schemas.features import AudioProcessRequest, ReframeRequest, SceneSplitRequest, TemplateImportRequest, TemplateNameRequest, TemplateRequest, TemplateSaveRequest, VocalSeparateRequest

router = APIRouter()

LUT_CATALOG = [
    {"id": "none", "name": "原片直出", "en": "Original", "code": "ORIGINAL", "swatch": "linear-gradient(135deg,#c7cede,#66718c 55%,#2c344b)"},
    {"id": "cinema", "name": "电影青橙", "en": "Cinema", "code": "CINEMA 01", "swatch": "linear-gradient(135deg,#ffbd76,#365f9d 55%,#18254c)"},
    {"id": "warm", "name": "胶片暖调", "en": "Film", "code": "FILM 02", "swatch": "linear-gradient(135deg,#ffe0a8,#d18d67 55%,#754b3d)"},
    {"id": "neon", "name": "霓虹夜色", "en": "Neon", "code": "NEON 03", "swatch": "linear-gradient(135deg,#ff58d2,#7454ff 55%,#163b9e)"},
    {"id": "forest", "name": "森系清透", "en": "Forest", "code": "FOREST 04", "swatch": "linear-gradient(135deg,#c5ffd9,#56bba1 55%,#1e6b70)"},
]


@lru_cache(maxsize=1)
def _ffmpeg_info(binary: str) -> dict[str, Any]:
    try:
        import subprocess
        proc = subprocess.run([binary, "-hide_banner", "-version"], capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace")
        first = (proc.stdout.splitlines() or [""])[0]
        return {"available": proc.returncode == 0, "version": first.split(" Copyright")[0].replace("ffmpeg version ", "").strip()}
    except Exception:
        return {"available": False, "version": None}


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    app = request.app
    settings = app.state.settings
    analyzer: BeatAnalyzer = app.state.analyzer
    devices = app.state.device_manager
    device_info = devices.describe()
    vocal = app.state.vocal
    ffmpeg_ok = shutil.which(settings.ffmpeg_bin) is not None or Path(settings.ffmpeg_bin).exists()
    torch_version = device_info.get("torch_version")
    model_ready = analyzer.model is not None and analyzer.warmup_done
    return {
        "status": "ok",
        "brand": "剑侠AI卡点工具",
        "version": __version__,
        "engine": "jianxia-engine",
        "api": "v1",
        "device": device_info["device"],
        "device_name": device_info["device_name"],
        "device_requested": device_info["requested"],
        "cuda_available": device_info["cuda_available"],
        "cuda_runtime": device_info["cuda_runtime"],
        "compute_capability": device_info["compute_capability"],
        "vram_total_mb": device_info["vram_total_mb"],
        "vram_free_mb": device_info["vram_free_mb"],
        "fallback": device_info["fallback"],
        "fallback_reason": device_info["fallback_reason"],
        "device_events": device_info["events"],
        "torch": torch_version,
        "ffmpeg": {**_ffmpeg_info(settings.ffmpeg_bin), "ready": ffmpeg_ok and _ffmpeg_info(settings.ffmpeg_bin)["available"]},
        "beat_model": {
            "name": "Beat This! final0", "engine": analyzer.model_present and "neural" or "fallback",
            "present": analyzer.model_present, "ready": model_ready, "warming": analyzer.model_present and not model_ready and analyzer.model_error is None,
            "fallback": "librosa-dynamic", "error": analyzer.model_error,
            "device": analyzer.model_device, "warmup_ms": analyzer.warmup_ms,
        },
        "vocal_model": {
            "name": "Demucs htdemucs", "ready": vocal.model_loaded, "warmup_done": vocal.warmup_done,
            "device": vocal.model_device, "warmup_ms": vocal.warmup_ms, "error": vocal.warmup_error,
        },
        "limits": {"max_clips": settings.max_render_cost, "max_pulse_shots": settings.max_pulse_shots, "max_upload_mb": settings.max_upload_mb},
        "features": [
            "beat_analysis", "image_beat_sync", "video_beat_sync", "transitions", "lut3d", "ffmpeg_render",
        "vocal_separation", "audio_toolbox", "scene_split", "reframe_studio", "job_cancel", "history",
            "rhythm_presets", "continuous_pulse", "hard_cut", "chunked_dense_render",
            "gpu_inference", "automatic_cpu_fallback", "torch_cuda",
        ],
        "demo_ready": (settings.data_dir / "demo" / "落日之后-示例音轨.wav").exists(),
    }


@router.get("/luts")
def get_luts() -> dict[str, Any]:
    return {"items": LUT_CATALOG}


@router.get("/assets")
def list_assets(request: Request, kind: str | None = None) -> dict[str, Any]:
    """List persisted audio/image/video assets for feature workspaces and uploaders."""
    store: AssetStore = request.app.state.store
    items = store.list(kind if kind in {"audio", "image", "video"} else None)
    return {"items": [
        {k: v for k, v in item.items() if k in {"id", "kind", "filename", "size", "duration", "source", "created_at"}}
        for item in items
    ]}


def _safe_name(name: str | None, fallback: str) -> str:
    return Path(name or fallback).name.replace("\x00", "").strip() or fallback


@router.post("/assets/audio", response_model=AudioAsset)
async def upload_audio(request: Request, file: UploadFile = File(...), transient: bool = False) -> AudioAsset:
    settings = request.app.state.settings
    store: AssetStore = request.app.state.store
    filename = _safe_name(file.filename, "audio")
    ext = Path(filename).suffix.lower()
    if ext not in AUDIO_EXTS:
        raise HTTPException(status_code=415, detail=f"不支持的音频格式 {ext or '（无扩展名）'}；支持 MP3 / WAV / M4A / FLAC / OGG")
    settings.ensure_dirs()
    tmp_dir = settings.uploads_dir / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = tmp_dir / f"{uuid.uuid4().hex}{ext}"
    total = 0
    max_bytes = settings.max_upload_mb * 1024 * 1024
    try:
        with tmp_path.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(status_code=413, detail=f"音频超过上限 {settings.max_upload_mb} MB")
                out.write(chunk)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
    if total == 0:
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="上传的音频文件为空")
    rec = store.register_uploaded_audio(filename, ext, tmp_path, total)
    if transient:
        rec["source"] = "directory"; store.add_record(rec)
    return AudioAsset(id=rec["id"], filename=rec["filename"], size=rec["size"])


@router.get("/assets/{asset_id}/audio")
def stream_audio_asset(request: Request, asset_id: str) -> FileResponse:
    """Stream a persisted audio asset for in-app audition (supports browser range seeks)."""
    store: AssetStore = request.app.state.store
    rec = store.get(asset_id)
    if not rec or rec.get("kind") != "audio":
        raise HTTPException(status_code=404, detail="音频素材不存在")
    path = Path(rec["path"])
    if not path.is_file():
        raise HTTPException(status_code=404, detail="音频文件已被移除")
    media_type = mimetypes.guess_type(rec.get("filename") or path.name)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/assets/{asset_id}/video")
def stream_video_asset(request: Request, asset_id: str) -> FileResponse:
    """Stream a persisted source video for the Reframe Studio preview with Range seeking."""
    store: AssetStore = request.app.state.store
    rec = store.get(asset_id)
    if not rec or rec.get("kind") != "video":
        raise HTTPException(status_code=404, detail="找不到视频素材")
    path = Path(rec["path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="源视频文件已不存在")
    media_type = mimetypes.guess_type(path.name)[0] or "video/mp4"
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/assets/{asset_id}/image")
def stream_image_asset(request: Request, asset_id: str) -> FileResponse:
    """Serve stored/generated image assets as lightweight template thumbnails."""
    store: AssetStore = request.app.state.store
    rec = store.get(asset_id)
    if not rec or rec.get("kind") != "image":
        raise HTTPException(status_code=404, detail="找不到图片素材")
    path = Path(rec["path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="图片文件已不存在")
    return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "image/png", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/assets/{asset_id}/thumb")
def asset_thumbnail(request: Request, asset_id: str) -> FileResponse:
    store: AssetStore = request.app.state.store
    rec = store.get(asset_id)
    if not rec or rec.get("kind") not in {"image", "video"}:
        raise HTTPException(status_code=404, detail="找不到可生成缩略图的素材")
    try:
        path = request.app.state.thumbnails.for_asset(rec)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/jobs/{job_id}/thumb")
def job_thumbnail(request: Request, job_id: str) -> FileResponse:
    job = request.app.state.jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="找不到任务记录")
    try:
        path = request.app.state.thumbnails.for_job(job)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.post("/assets/media", response_model=UploadMediaResponse)
async def upload_media(request: Request, files: list[UploadFile] = File(...), transient: bool = False) -> UploadMediaResponse:
    settings = request.app.state.settings
    store: AssetStore = request.app.state.store
    settings.ensure_dirs()
    tmp_dir = settings.uploads_dir / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    max_bytes = settings.max_upload_mb * 1024 * 1024
    accepted: list[MediaAsset] = []
    rejected: list[dict[str, str]] = []
    for upload in files:
        filename = _safe_name(upload.filename, "media")
        ext = Path(filename).suffix.lower()
        kind = media_kind_for_suffix(ext)
        if not kind:
            rejected.append({"filename": filename, "reason": f"不支持的素材格式 {ext or '（无扩展名）'}"})
            await upload.close()
            continue
        tmp_path = tmp_dir / f"{uuid.uuid4().hex}{ext}"
        total = 0
        try:
            with tmp_path.open("wb") as out:
                while True:
                    chunk = await upload.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError(f"超过上限 {settings.max_upload_mb} MB")
                    out.write(chunk)
        except Exception as exc:  # noqa: BLE001
            tmp_path.unlink(missing_ok=True)
            rejected.append({"filename": filename, "reason": str(exc)})
            continue
        finally:
            await upload.close()
        if total == 0:
            tmp_path.unlink(missing_ok=True)
            rejected.append({"filename": filename, "reason": "空文件"})
            continue
        rec = store.register_uploaded_media(filename, kind, ext, tmp_path, total)
        if transient:
            rec["source"] = "directory"; store.add_record(rec)
        accepted.append(MediaAsset(id=rec["id"], kind=kind, filename=rec["filename"], size=rec["size"], source="upload"))
    if not accepted and rejected:
        raise HTTPException(status_code=415, detail="没有可用素材：" + "；".join(f"{r['filename']} {r['reason']}" for r in rejected[:3]))
    return UploadMediaResponse(items=accepted, rejected=rejected)


@router.post("/assets/scan", response_model=UploadMediaResponse)
def scan_media_folder(request: Request, body: ScanRequest) -> UploadMediaResponse:
    store: AssetStore = request.app.state.store
    raw = body.path.strip().strip('"')
    folder = Path(raw).expanduser()
    if not folder.exists():
        raise HTTPException(status_code=404, detail=f"素材文件夹不存在：{raw}")
    if not folder.is_dir():
        raise HTTPException(status_code=400, detail="路径不是文件夹")
    accepted: list[MediaAsset] = []
    rejected: list[dict[str, str]] = []
    files = sorted((p for p in folder.iterdir() if p.is_file()), key=lambda p: p.name.lower())
    if len(files) > 400:
        files = files[:400]
    for path in files:
        if path.name.startswith(".") or path.name.lower().startswith("output_"):
            continue
        kind = media_kind_for_suffix(path.suffix)
        if not kind:
            continue
        try:
            rec = store.register_local_media(path, kind)
            accepted.append(MediaAsset(id=rec["id"], kind=kind, filename=rec["filename"], size=rec["size"], source="local"))
        except OSError as exc:
            rejected.append({"filename": path.name, "reason": str(exc)})
    if not accepted:
        raise HTTPException(status_code=404, detail="该目录下没有找到支持的图片或视频素材")
    return UploadMediaResponse(items=accepted, rejected=rejected)


@router.post("/assets/scan-audio")
def scan_audio_directory(request: Request, body: ScanRequest) -> dict[str, Any]:
    """Register supported audio files from a chosen directory in place, without copying or adding to My Assets."""
    store: AssetStore = request.app.state.store
    folder = Path(body.path.strip().strip('"')).expanduser()
    if not folder.is_dir(): raise HTTPException(status_code=404, detail=f"素材文件夹不存在：{body.path}")
    files = sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS and not p.name.startswith(".")), key=lambda p: p.name.lower())
    if not files: raise HTTPException(status_code=404, detail="该目录顶层没有找到支持的音频文件")
    items = []
    for path in files[:400]:
        try:
            rec = store.register_local_media(path, "audio", source="directory")
            if rec.get("source") != "directory":
                rec["source"] = "directory"; store.add_record(rec)
            items.append({"id": rec["id"], "kind": "audio", "filename": rec["filename"], "size": rec["size"], "source": "directory"})
        except OSError:
            continue
    if not items: raise HTTPException(status_code=400, detail="无法读取目录中的音频文件")
    return {"items": items, "count": len(items)}


@router.post("/analyze", response_model=AnalysisResult)
def analyze_audio(request: Request, body: AnalyzeRequest) -> dict[str, Any]:
    store: AssetStore = request.app.state.store
    analyzer: BeatAnalyzer = request.app.state.analyzer
    rec = store.get(body.audio_id)
    if not rec or rec.get("kind") != "audio":
        raise HTTPException(status_code=404, detail="找不到音频素材，请重新上传音乐")
    try:
        result = analyzer.analyze(body.audio_id, Path(rec["path"]), rec["filename"], body.mode)
        # Enrich cached registry metadata with the measured duration.
        if rec.get("duration") is None:
            rec["duration"] = result["duration"]
            store.add_record(rec)
        return result
    except AnalysisError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"节拍分析失败：{exc}") from exc


@router.post("/render", response_model=JobView)
def create_render(request: Request, body: RenderRequest) -> dict[str, Any]:
    return _submit_render(request, body).view()


def _submit_render(request: Request, body: RenderRequest):
    app = request.app
    renderer: VideoRenderer = app.state.renderer
    jobs: JobManager = app.state.jobs
    store: AssetStore = app.state.store
    if not store.get(body.audio_id):
        raise HTTPException(status_code=404, detail="找不到音频素材，请重新选择音乐")
    missing = [mid for mid in body.media_ids if not store.get(mid)]
    if missing:
        raise HTTPException(status_code=404, detail=f"有 {len(missing)} 个素材已失效，请重新选择素材")

    def worker(job_id: str, report):
        return renderer.render(job_id, report, body, cancel_check=lambda: jobs.is_cancel_requested(job_id))

    job = jobs.submit("render", worker, batch_id=body.batch_id, batch_name=body.batch_name, batch_index=body.batch_index, task_title=body.task_title)
    payload_dir = app.state.settings.data_dir / "render_payloads"
    try:
        payload_dir.mkdir(parents=True, exist_ok=True)
        (payload_dir / f"{job.id}.json").write_text(body.model_dump_json(), encoding="utf-8")
    except OSError:
        pass
    return job


@router.post("/render/batch")
def create_render_batch(request: Request, body: RenderBatchRequest) -> dict[str, Any]:
    # Validate every snapshot before submitting anything; a bad later item never leaves a partial batch.
    store = request.app.state.store
    for item in body.tasks:
        if not store.get(item.audio_id):
            raise HTTPException(status_code=404, detail="批次中有音频素材已失效，请重新选择音乐")
        if any(not store.get(mid) for mid in item.media_ids):
            raise HTTPException(status_code=404, detail="批次中有图片或视频素材已失效，请重新选择")
    return {"items": [_submit_render(request, item).view() for item in body.tasks]}


@router.post("/jobs/{job_id}/retry", response_model=JobView)
def retry_render_job(request: Request, job_id: str) -> dict[str, Any]:
    app = request.app; jobs: JobManager = app.state.jobs
    old = jobs.get(job_id)
    if not old: raise HTTPException(status_code=404, detail="找不到原任务")
    kinds = {
        "render": (RenderRequest, "render_payloads"),
        "template": (TemplateRequest, "template_payloads"),
        "vocal": (VocalSeparateRequest, "vocal_payloads"),
        "audio-tool": (AudioProcessRequest, "audio_payloads"),
        "scene-split": (SceneSplitRequest, "scene_payloads"),
        "reframe": (ReframeRequest, "reframe_payloads"),
    }
    if old["kind"] not in kinds: raise HTTPException(status_code=400, detail="该任务类型不支持按快照重试")
    if old["status"] in {"queued", "running"}: raise HTTPException(status_code=409, detail="任务仍在队列中")
    model, folder = kinds[old["kind"]]
    path = app.state.settings.data_dir / folder / f"{job_id}.json"
    if not path.is_file(): raise HTTPException(status_code=400, detail="这条历史任务没有保存可重试的配置")
    try:
        body = model.model_validate_json(path.read_text(encoding="utf-8"))
    except Exception as exc: raise HTTPException(status_code=400, detail=f"重试配置无法读取：{exc}") from exc
    if old["kind"] == "template": return _submit_template(request, body).view()
    if old["kind"] == "vocal": return start_vocal_separation(request, body)
    if old["kind"] == "audio-tool": return start_audio_process(request, body)
    if old["kind"] == "scene-split": return start_scene_split(request, body)
    if old["kind"] == "reframe": return start_reframe(request, body)
    return _submit_render(request, body).view()


@router.get("/jobs/queue")
def get_job_queue(request: Request) -> dict[str, Any]:
    return {"items": request.app.state.jobs.active()}


@router.get("/jobs/{job_id}", response_model=JobView)
def get_job(request: Request, job_id: str) -> dict[str, Any]:
    job = request.app.state.jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="任务不存在或已被清理")
    return job


@router.get("/jobs")
def list_jobs(request: Request, limit: int = 12) -> dict[str, Any]:
    return {"items": request.app.state.jobs.recent(max(1, min(50, limit)))}


@router.post("/jobs/delete")
def delete_jobs(request: Request, body: JobDeleteRequest) -> dict[str, list[str]]:
    """Batch-remove finished task records; output files stay in data/outputs."""
    return request.app.state.jobs.delete_many(body.job_ids)


def _save_runtime_payload(request: Request, job, folder: str, body) -> None:
    try:
        target = request.app.state.settings.data_dir / folder
        target.mkdir(parents=True, exist_ok=True)
        (target / f"{job.id}.json").write_text(body.model_dump_json(), encoding="utf-8")
    except OSError:
        pass


# ─────────────── v0.3.0 · Feature expansion job endpoints ───────────────
@router.post("/vocal/separate", response_model=JobView)
def start_vocal_separation(request: Request, body: VocalSeparateRequest) -> dict[str, Any]:
    app = request.app
    if not app.state.store.get(body.audio_id):
        raise HTTPException(status_code=404, detail="找不到音频素材，请重新选择音乐")
    jobs: JobManager = app.state.jobs
    separator = app.state.vocal
    job = jobs.submit("vocal", lambda job_id, report: separator.separate(job_id, report, body, cancel_check=lambda: jobs.is_cancel_requested(job_id)), batch_id=body.batch_id, batch_name=body.batch_name, batch_index=body.batch_index, task_title=body.task_title)
    _save_runtime_payload(request, job, "vocal_payloads", body); return job.view()


@router.post("/audio/process", response_model=JobView)
def start_audio_process(request: Request, body: AudioProcessRequest) -> dict[str, Any]:
    app = request.app
    if not app.state.store.get(body.audio_id):
        raise HTTPException(status_code=404, detail="找不到音频素材，请先上传或选择音乐")
    jobs: JobManager = app.state.jobs
    processor = app.state.audio_processor
    job = jobs.submit("audio-tool", lambda job_id, report: processor.process(job_id, report, body, cancel_check=lambda: jobs.is_cancel_requested(job_id)), batch_id=body.batch_id, batch_name=body.batch_name, batch_index=body.batch_index, task_title=body.task_title)
    _save_runtime_payload(request, job, "audio_payloads", body); return job.view()


@router.post("/video/scene-split", response_model=JobView)
def start_scene_split(request: Request, body: SceneSplitRequest) -> dict[str, Any]:
    app = request.app
    missing = [vid for vid in body.video_ids if not app.state.store.get(vid)]
    if missing:
        raise HTTPException(status_code=404, detail=f"有 {len(missing)} 个视频素材已失效，请重新选择")
    jobs: JobManager = app.state.jobs
    splitter = app.state.scene_splitter
    job = jobs.submit("scene-split", lambda job_id, report: splitter.split(job_id, report, body, cancel_check=lambda: jobs.is_cancel_requested(job_id)), batch_id=body.batch_id, batch_name=body.batch_name, batch_index=body.batch_index, task_title=body.task_title)
    _save_runtime_payload(request, job, "scene_payloads", body); return job.view()


@router.get("/reframe/meta/{video_id}")
def reframe_metadata(request: Request, video_id: str) -> dict[str, Any]:
    from ...video.reframe_service import ReframeError
    try:
        return request.app.state.reframe.metadata(video_id)
    except ReframeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/reframe/process", response_model=JobView)
def start_reframe(request: Request, body: ReframeRequest) -> dict[str, Any]:
    from ...video.reframe_service import ReframeError
    app = request.app
    try:
        app.state.reframe.metadata(body.video_id)
    except ReframeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    jobs: JobManager = app.state.jobs
    service = app.state.reframe
    job = jobs.submit("reframe", lambda job_id, report: service.render(job_id, report, body, cancel_check=lambda: jobs.is_cancel_requested(job_id)), batch_id=body.batch_id, batch_name=body.batch_name, batch_index=body.batch_index, task_title=body.task_title)
    _save_runtime_payload(request, job, "reframe_payloads", body); return job.view()


@router.get("/templates")
def template_catalog(request: Request) -> dict[str, Any]:
    return {"items": request.app.state.templates.catalog()}


@router.get("/templates/{template_id}/descriptor")
def template_descriptor(request: Request, template_id: str) -> dict[str, Any]:
    try:
        return request.app.state.templates.export_template(template_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/templates/render", response_model=JobView)
def start_template(request: Request, body: TemplateRequest) -> dict[str, Any]:
    return _submit_template(request, body).view()


def _submit_template(request: Request, body: TemplateRequest):
    app = request.app
    if not app.state.store.get(body.audio_id): raise HTTPException(status_code=400, detail="请先选择音乐")
    if not app.state.store.many(body.media_ids): raise HTTPException(status_code=400, detail="请先选择素材")
    jobs = app.state.jobs; service = app.state.templates
    job = jobs.submit("template", lambda job_id, report: service.generate(job_id, report, body, cancel_check=lambda: jobs.is_cancel_requested(job_id)), batch_id=body.batch_id, batch_name=body.batch_name, batch_index=body.batch_index, task_title=body.task_title)
    payload_dir = app.state.settings.data_dir / "template_payloads"
    try:
        payload_dir.mkdir(parents=True, exist_ok=True)
        (payload_dir / f"{job.id}.json").write_text(body.model_dump_json(), encoding="utf-8")
    except OSError:
        pass
    return job


@router.post("/templates/import")
def import_template_video(request: Request, body: TemplateImportRequest) -> dict[str, Any]:
    try:
        return request.app.state.templates.import_video(body.video_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/templates/save")
def save_template(request: Request, body: TemplateSaveRequest) -> dict[str, Any]:
    try: return request.app.state.templates.save_template(body)
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/templates/{template_id}/rename")
def rename_template(request: Request, template_id: str, body: TemplateNameRequest) -> dict[str, Any]:
    try: return request.app.state.templates.rename_template(template_id, body.name)
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/templates/{template_id}")
def delete_template(request: Request, template_id: str) -> dict[str, Any]:
    try: return request.app.state.templates.delete_template(template_id)
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/templates/{template_id}/copy")
def copy_template(request: Request, template_id: str) -> dict[str, Any]:
    try: return request.app.state.templates.copy_template(template_id)
    except ValueError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/templates/import-descriptor")
def import_descriptor(request: Request, body: dict[str, Any]) -> dict[str, Any]:
    try: return request.app.state.templates.import_descriptor(body)
    except (ValueError, TypeError) as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/jobs/{job_id}/cancel", response_model=JobView)
def cancel_job(request: Request, job_id: str) -> dict[str, Any]:
    jobs: JobManager = request.app.state.jobs
    existing = jobs.get(job_id)
    if not existing:
        raise HTTPException(status_code=404, detail="任务不存在或已被清理")
    view = jobs.request_cancel(job_id)
    if view is None:
        raise HTTPException(status_code=409, detail="任务已经结束，无法取消")
    return view


@router.get("/demo/session", response_model=DemoSessionResponse)
def demo_session(request: Request) -> DemoSessionResponse:
    raise HTTPException(status_code=410, detail="内置演示素材已移除，请使用「我的素材」中的真实素材")


@router.post("/system/open-outputs")
def open_outputs(request: Request) -> dict[str, Any]:
    """Reveal the local outputs folder. Only ever opens the engine-owned directory."""
    settings = request.app.state.settings
    target = settings.outputs_dir.resolve()
    if os.name == "nt":
        os.startfile(str(target))  # type: ignore[attr-defined]
    else:
        import subprocess
        subprocess.Popen(["xdg-open", str(target)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"opened": True, "path": str(target)}


@router.get("/system/browse-directory")
def browse_directory(request: Request, path: str | None = None, kind: str = "mixed") -> dict[str, Any]:
    """In-app local folder browser that always shows supported files alongside folders."""
    settings = request.app.state.settings
    library = settings.data_dir / "library"
    default = library / {"image": "图片", "video": "视频", "audio": "音乐"}.get(kind, "")
    target = Path(path).expanduser() if path else default
    try:
        target = target.resolve()
        if not target.is_dir(): target = default.resolve()
    except OSError:
        target = default.resolve()
    wanted = {"audio"} if kind == "audio" else ({"image"} if kind == "image" else ({"video"} if kind == "video" else {"image", "video"}))
    directories = []; files = []
    try:
        for child in target.iterdir():
            if child.name.startswith(".") or child.name.startswith("$"):
                continue
            try:
                if child.is_dir():
                    directories.append({"name": child.name, "path": str(child)})
                elif child.is_file():
                    media_kind = "audio" if child.suffix.lower() in AUDIO_EXTS else media_kind_for_suffix(child.suffix)
                    if media_kind in wanted:
                        files.append({"name": child.name, "path": str(child), "kind": media_kind, "size": child.stat().st_size})
            except OSError:
                continue
    except OSError as exc:
        raise HTTPException(status_code=403, detail=f"无法读取目录：{exc}") from exc
    directories.sort(key=lambda x: x["name"].lower()); files.sort(key=lambda x: x["name"].lower())
    parent = str(target.parent) if target.parent != target else None
    roots = [{"name": "素材库", "path": str(library)}, {"name": "图片", "path": str(library / "图片")}, {"name": "视频", "path": str(library / "视频")}, {"name": "音乐", "path": str(library / "音乐")}]
    if os.name == "nt":
        for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            drive = Path(f"{letter}:\\")
            try:
                if drive.exists(): roots.append({"name": f"{letter}: 盘", "path": str(drive)})
            except OSError:
                pass
    return {"path": str(target), "parent": parent, "kind": kind, "directories": directories, "files": files, "roots": roots}


# Folder-first library: directories are authoritative; assets.json is updated only for renderer compatibility.
@router.get("/library/config")
def library_config(request: Request) -> dict[str, Any]:
    return request.app.state.library.public_config()


@router.put("/library/config")
def update_library_config(request: Request, body: dict[str, Any]) -> dict[str, Any]:
    try: return request.app.state.library.update_config(body)
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/library/items")
def library_items(request: Request) -> dict[str, Any]:
    return request.app.state.library.scan()


@router.post("/library/scan")
def scan_library(request: Request) -> dict[str, Any]:
    return request.app.state.library.scan()


@router.post("/library/external")
def add_library_external(request: Request, body: dict[str, Any]) -> dict[str, Any]:
    try: return request.app.state.library.add_external(str(body.get("name") or ""), str(body.get("path") or ""), bool(body.get("recursive", True)))
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/library/external/{ext_id}")
def update_library_external(request: Request, ext_id: str, body: dict[str, Any]) -> dict[str, Any]:
    try: return request.app.state.library.update_external(ext_id, body)
    except ValueError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/library/external/{ext_id}")
def delete_library_external(request: Request, ext_id: str) -> dict[str, Any]:
    try: return request.app.state.library.remove_external(ext_id)
    except ValueError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/library/upload")
async def import_library_files(request: Request, files: list[UploadFile] = File(...)) -> dict[str, Any]:
    payload = [(item.filename or "unnamed", item.file) for item in files]
    try:
        return request.app.state.library.import_files(payload)
    finally:
        for item in files:
            await item.close()


@router.post("/library/open")
def open_library_folder(request: Request, body: dict[str, Any]) -> dict[str, Any]:
    lib = request.app.state.library
    which = str(body.get("which") or "root")
    if which == "root": target = Path(lib.config["root"])
    else:
        ext = next((x for x in lib.config["external"] if x["id"] == which), None)
        if not ext: raise HTTPException(status_code=404, detail="找不到目录")
        target = Path(ext["path"])
    if not target.exists(): raise HTTPException(status_code=404, detail="目录不存在")
    try:
        if os.name == "nt": os.startfile(str(target))  # type: ignore[attr-defined]
        else: raise OSError("当前平台请手动打开该目录")
        return {"ok": True, "path": str(target)}
    except OSError as exc: raise HTTPException(status_code=400, detail=f"无法打开目录：{exc}") from exc


@router.get("/system/storage")
def storage_usage(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    paths = {"library": settings.data_dir / "library", "outputs": settings.outputs_dir, "thumbnails": settings.cache_dir / "thumbnails", "jobs": settings.jobs_dir, "templates": settings.data_dir / "templates", "logs": settings.data_dir / "logs"}
    result = {}
    for key, path in paths.items():
        size, count = _directory_size(path)
        result[key] = {"bytes": size, "files": count, "path": str(path)}
    return result


@router.post("/system/cleanup")
def cleanup_storage(request: Request, body: dict[str, Any]) -> dict[str, Any]:
    settings = request.app.state.settings; target = str(body.get("target") or "")
    if target not in {"thumbnails", "jobs-work"}: raise HTTPException(status_code=400, detail="不支持的清理类型")
    freed = 0
    if target == "thumbnails":
        root = settings.cache_dir / "thumbnails"
        freed, _ = _directory_size(root)
        if root.exists():
            for child in list(root.iterdir()):
                if child.is_dir(): shutil.rmtree(child, ignore_errors=True)
                else: child.unlink(missing_ok=True)
    else:
        active_ids = {item["id"] for item in request.app.state.jobs.active()}
        for work in settings.jobs_dir.glob("*/work"):
            if not work.is_dir() or work.parent.name in active_ids:
                continue
            size, _ = _directory_size(work); freed += size
            shutil.rmtree(work, ignore_errors=True)
    return {"ok": True, "target": target, "freed_bytes": freed}


@router.post("/system/diagnostics/export")
def export_diagnostics(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    logs = settings.data_dir / "logs"; logs.mkdir(parents=True, exist_ok=True)
    stamp = time_module.strftime("%Y%m%d_%H%M%S"); target = logs / f"jianxia-diagnostics-{stamp}.zip"
    info = {"version": __version__, "platform": os.name, "python": __import__("sys").version, "generated_at": stamp}
    try:
        health = request.app.state.devices.result_meta
        info["device"] = health
    except Exception: pass
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("diagnostics.json", __import__("json").dumps(info, ensure_ascii=False, indent=2))
        for log in list(logs.glob("*.log"))[-5:]:
            try:
                text = log.read_text(encoding="utf-8", errors="replace")[-200000:]
                z.writestr("logs/" + log.name, text)
            except OSError: pass
    return {"ok": True, "path": str(target), "size": target.stat().st_size}
