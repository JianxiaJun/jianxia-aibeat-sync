from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from .api import AspectName, CreateMode, LightFxDirection, LightFxMode, LutName, SortName
from pydantic import field_validator


# ─────────────── 4A · Vocal separation ───────────────
class QueueMeta(BaseModel):
    batch_id: str | None = Field(default=None, max_length=80)
    batch_name: str | None = Field(default=None, max_length=160)
    batch_index: int | None = Field(default=None, ge=1, le=9999)
    task_title: str | None = Field(default=None, max_length=180)


class VocalSeparateRequest(QueueMeta):
    audio_id: str
    split_seconds: float = Field(default=0.0, ge=0.0, le=1800.0)
    output_format: Literal["wav", "flac", "mp3"] = "wav"
    bitrate: int = Field(default=192, ge=96, le=320)


class AudioFileOut(BaseModel):
    filename: str
    url: str
    size: int
    duration: float | None = None


class VocalSegmentOut(BaseModel):
    index: int
    start: float
    end: float
    vocals: AudioFileOut
    accompaniment: AudioFileOut


class VocalSeparateResult(BaseModel):
    job_id: str
    title: str
    duration: float
    vocals: AudioFileOut
    accompaniment: AudioFileOut
    split_seconds: float
    segments: list[VocalSegmentOut]
    engine: str
    elapsed_seconds: float
    output_format: str = "wav"
    bitrate: int | None = None
    directory: str
    device_used: str | None = None
    device_name: str | None = None
    fallback_reason: str | None = None
    inference_ms: int | None = None


# ─────────────── 4B · Audio toolbox ───────────────
AudioToolMode = Literal[
    "composite", "trim", "volume", "fade", "silence_remove",
    "pitch_tempo", "effects", "denoise", "smart_split",
]
AudioOutFormat = Literal["mp3", "wav", "ogg", "flac"]
AudioEffectName = Literal["reverb", "echo", "chorus", "warm"]


class AudioProcessRequest(QueueMeta):
    audio_id: str
    mode: AudioToolMode = "composite"
    start_time: float | None = Field(default=None, ge=0.0, le=36000.0)
    end_time: float | None = Field(default=None, ge=0.0, le=36000.0)
    volume_db: float = Field(default=0.0, ge=-30.0, le=30.0)
    normalize: bool = False
    fade_in: float = Field(default=0.0, ge=0.0, le=30.0)
    fade_out: float = Field(default=0.0, ge=0.0, le=30.0)
    pitch_semitones: float = Field(default=0.0, ge=-12.0, le=12.0)
    tempo: float = Field(default=1.0, ge=0.5, le=2.0)
    effect: AudioEffectName = "reverb"
    denoise_strength: float = Field(default=18.0, ge=1.0, le=40.0)
    silence_db: float = Field(default=-38.0, ge=-70.0, le=-20.0)
    split_top_db: float = Field(default=35.0, ge=10.0, le=80.0)
    min_segment_seconds: float = Field(default=0.6, ge=0.1, le=30.0)
    output_format: AudioOutFormat = "mp3"
    mp3_bitrate: Literal["128k", "192k", "256k", "320k"] = "192k"


class AudioProcessResult(BaseModel):
    job_id: str
    mode: AudioToolMode
    title: str
    engine: str
    output_format: AudioOutFormat
    outputs: list[AudioFileOut]
    elapsed_seconds: float
    applied_filters: list[str]
    input_duration: float
    output_duration: float | None = None
    removed_silence_seconds: float | None = None
    log: list[str]


# ─────────────── 4C · Scene split ───────────────
class SceneSplitRequest(QueueMeta):
    video_ids: list[str] = Field(min_length=1, max_length=12)
    threshold: float = Field(default=27.0, ge=1.0, le=100.0)
    min_scene_frames: int = Field(default=15, ge=1, le=900)
    reencode: bool = True


ReframeLayout = Literal["pad_black", "blur", "triptych", "crop_fill", "split_screen"]


class ReframeCropKeyframe(BaseModel):
    t: float = Field(ge=0.0, le=86400.0)
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    width: float = Field(gt=0.0, le=1.0)
    height: float = Field(gt=0.0, le=1.0)


class ReframeRequest(QueueMeta):
    video_id: str
    target_width: int = Field(default=1920, ge=64, le=3840)
    target_height: int = Field(default=1080, ge=64, le=3840)
    layout: ReframeLayout = "pad_black"
    background_color: str = "#000000"
    blur_sigma: int = Field(default=40, ge=4, le=100)
    background_dim: int = Field(default=15, ge=0, le=70)
    background_saturation: int = Field(default=110, ge=0, le=180)
    triptych_gap: int = Field(default=0, ge=0, le=260)
    crop_x: float | None = Field(default=None, ge=0.0, le=1.0)
    crop_y: float | None = Field(default=None, ge=0.0, le=1.0)
    crop_width: float | None = Field(default=None, gt=0.0, le=1.0)
    crop_height: float | None = Field(default=None, gt=0.0, le=1.0)
    tracking_mode: Literal["static", "keyframes", "auto"] = "static"
    crop_keyframes: list[ReframeCropKeyframe] = Field(default_factory=list, max_length=240)
    video_ids: list[str] = Field(default_factory=list, max_length=2)

    @field_validator("background_color")
    @classmethod
    def valid_background_color(cls, value: str) -> str:
        value = value.strip()
        if len(value) != 7 or not value.startswith("#") or any(c not in "0123456789abcdefABCDEF" for c in value[1:]):
            raise ValueError("背景颜色必须是 #RRGGBB")
        return value.upper()


class TemplateRequest(BaseModel):
    template_id: str = "first_memory_vertical"
    audio_id: str
    media_ids: list[str] = Field(min_length=1, max_length=120)
    lut: LutName = "cinema"
    fx_mode: LightFxMode = "off"
    fx_intensity: int = Field(default=35, ge=0, le=100)
    fx_direction: LightFxDirection = "auto"
    duration_frames: list[int] = Field(default_factory=list, max_length=80)
    slot_assignments: dict[int, str] = Field(default_factory=dict)
    fill_strategy: Literal["sequential", "sequential_unique", "random", "random_unique"] = "sequential"
    slot_starts: dict[int, int] = Field(default_factory=dict)
    audio_start_seconds: float = Field(default=0.0, ge=0.0, le=3600.0)
    slot_motions: dict[int, str] = Field(default_factory=dict)
    slot_transitions: dict[int, str] = Field(default_factory=dict)
    slot_transition_frames: dict[int, int] = Field(default_factory=dict)
    slot_motion_strength: dict[int, float] = Field(default_factory=dict)
    slot_motion_easing: dict[int, str] = Field(default_factory=dict)
    batch_id: str | None = Field(default=None, max_length=80)
    batch_name: str | None = Field(default=None, max_length=160)
    batch_index: int | None = Field(default=None, ge=1, le=9999)
    task_title: str | None = Field(default=None, max_length=180)


class TemplateSaveRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    frames: list[int] = Field(min_length=1, max_length=80)
    slot_motions: dict[int, str] = Field(default_factory=dict)
    slot_transitions: dict[int, str] = Field(default_factory=dict)
    slot_transition_frames: dict[int, int] = Field(default_factory=dict)
    slot_motion_strength: dict[int, float] = Field(default_factory=dict)
    slot_motion_easing: dict[int, str] = Field(default_factory=dict)
    cover_asset_id: str | None = None


class TemplateNameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class TemplateImportRequest(BaseModel):
    video_id: str


class SceneClipOut(BaseModel):
    index: int
    filename: str
    url: str
    size: int
    start: float
    end: float
    duration: float
    start_frame: int
    end_frame: int


class SceneVideoResult(BaseModel):
    video_id: str
    filename: str
    source_duration: float
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    scenes: list[SceneClipOut]


class SceneSplitResult(BaseModel):
    job_id: str
    detector: str
    threshold: float
    min_scene_frames: int
    min_scene_seconds: float
    reencoded: bool
    inputs: list[SceneVideoResult]
    total_clips: int
    elapsed_seconds: float
