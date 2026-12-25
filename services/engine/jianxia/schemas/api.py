from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


AspectName = Literal["portrait", "landscape", "square"]
CreateMode = Literal["image", "video", "mixed"]
TransitionName = Literal[
    "none", "random", "fade", "slideleft", "slideright", "slideup", "zoom", "dissolve", "blur",
    "wipeleft", "wiperight", "wipeup", "wipedown",
    "smoothleft", "smoothright", "smoothup", "smoothdown",
    "circleopen", "circleclose", "radial", "pixelize", "fadewhite", "fadeblack", "distance", "fadegrays",
]
LutName = Literal[
    "none", "cinema", "warm", "neon", "forest", "random",
    "ice", "blackgold", "sakura", "sunset", "midnight", "lime", "vintage", "mono",
]
LightFxMode = Literal["off", "breath", "ambient", "sweep", "border", "full"]
LightFxDirection = Literal["auto", "down", "up", "right", "left"]
SortName = Literal["random", "name", "queue"]
DetectMode = Literal["beat", "strong"]
BeatPreset = Literal["classic", "strong", "pulse", "soft", "custom"]
RhythmMode = Literal["strength", "pulse"]
PulseTransitionMode = Literal["hard", "accent", "light", "full", "fixed"]


class AudioAsset(BaseModel):
    id: str
    kind: Literal["audio"] = "audio"
    filename: str
    size: int
    duration: float | None = None


class MediaAsset(BaseModel):
    id: str
    kind: Literal["image", "video"]
    filename: str
    size: int
    duration: float | None = None
    source: Literal["upload", "local", "demo"] = "upload"


class UploadMediaResponse(BaseModel):
    items: list[MediaAsset]
    rejected: list[dict[str, str]] = Field(default_factory=list)


class ScanRequest(BaseModel):
    path: str = Field(min_length=1, max_length=1000)


class BeatPoint(BaseModel):
    t: float
    strength: float
    downbeat: bool = False


class AnalysisResult(BaseModel):
    audio_id: str
    filename: str
    duration: float
    sample_rate: int
    bpm: float
    beat_count: int
    downbeat_count: int
    engine: str
    mode: DetectMode
    peaks: list[float]
    beats: list[BeatPoint]
    suggested_threshold: float
    analyzed_ms: int
    warning: str | None = None
    device_used: str | None = None
    device_name: str | None = None
    fallback_reason: str | None = None
    inference_ms: int | None = None


class AnalyzeRequest(BaseModel):
    audio_id: str
    mode: DetectMode = "beat"


class RenderRequest(BaseModel):
    audio_id: str
    media_ids: list[str] = Field(default_factory=list, max_length=400)
    mode: CreateMode = "image"
    aspect: AspectName = "portrait"
    fps: int = Field(default=30, ge=15, le=60)
    transition: TransitionName = "random"
    transition_duration: float = Field(default=0.09, ge=0.03, le=0.25)
    threshold: float = Field(default=0.48, ge=0.05, le=0.98)
    beat_offset: float = Field(default=0.0, ge=-0.5, le=0.5)
    lut: LutName = "cinema"
    sort: SortName = "random"
    detect_mode: DetectMode = "beat"
    seed: int | None = None
    beat_preset: BeatPreset = "custom"
    rhythm_mode: RhythmMode = "strength"
    pulse_step: int = Field(default=1, ge=1, le=4)
    pulse_transition_mode: PulseTransitionMode | None = None
    fx_mode: LightFxMode = "off"
    fx_intensity: int = Field(default=35, ge=0, le=100)
    fx_direction: LightFxDirection = "auto"
    batch_id: str | None = Field(default=None, max_length=80)
    batch_name: str | None = Field(default=None, max_length=160)
    batch_index: int | None = Field(default=None, ge=1, le=9999)
    task_title: str | None = Field(default=None, max_length=180)


class JobView(BaseModel):
    id: str
    kind: str
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    progress: float
    stage: str
    message: str
    created_at: float
    updated_at: float
    result: dict[str, Any] | None = None
    error: str | None = None
    batch_id: str | None = None
    batch_name: str | None = None
    batch_index: int | None = None
    task_title: str | None = None
    queue_position: int = 0
    output_missing: bool = False


class RenderBatchRequest(BaseModel):
    tasks: list[RenderRequest] = Field(min_length=1, max_length=5)


class DemoSessionResponse(BaseModel):
    audio: AudioAsset
    media: list[MediaAsset]
    demo: bool = True


class JobDeleteRequest(BaseModel):
    job_ids: list[str] = Field(min_length=1, max_length=200)
