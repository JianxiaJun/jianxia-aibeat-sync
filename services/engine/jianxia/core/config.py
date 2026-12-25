from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    project_root: Path
    data_dir: Path
    web_dist: Path
    models_dir: Path
    luts_dir: Path
    ffmpeg_bin: str
    ffprobe_bin: str
    host: str = "127.0.0.1"
    port: int = 8765
    max_upload_mb: int = 800
    max_render_cost: int = 54
    max_pulse_shots: int = 720
    torch_device: str = "auto"
    warmup_model: bool = True

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def outputs_dir(self) -> Path:
        return self.data_dir / "outputs"

    @property
    def jobs_dir(self) -> Path:
        return self.data_dir / "jobs"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def registry_path(self) -> Path:
        return self.data_dir / "assets.json"

    def ensure_dirs(self) -> None:
        for path in (
            self.data_dir,
            self.uploads_dir,
            self.outputs_dir,
            self.jobs_dir,
            self.cache_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


def _default_project_root() -> Path:
    # services/engine/jianxia/core/config.py -> repository root
    return Path(__file__).resolve().parents[4]


def _env_path(name: str, default: Path) -> Path:
    value = os.environ.get(name)
    return Path(value).resolve() if value else default


def load_settings() -> Settings:
    root = Path(os.environ.get("JIANXIA_PROJECT_ROOT", _default_project_root())).resolve()
    data_dir = Path(os.environ.get("JIANXIA_DATA_DIR", root / "data")).resolve()
    ffmpeg = os.environ.get("JIANXIA_FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"
    ffprobe = os.environ.get("JIANXIA_FFPROBE") or shutil.which("ffprobe") or "ffprobe"
    return Settings(
        project_root=root,
        data_dir=data_dir,
        web_dist=_env_path("JIANXIA_WEB_DIST", root / "apps" / "web" / "dist"),
        models_dir=_env_path("JIANXIA_MODELS_DIR", root / "resources" / "models"),
        luts_dir=_env_path("JIANXIA_LUTS_DIR", root / "resources" / "luts"),
        ffmpeg_bin=ffmpeg,
        ffprobe_bin=ffprobe,
        host=os.environ.get("JIANXIA_HOST", "127.0.0.1"),
        port=int(os.environ.get("JIANXIA_PORT", "8765")),
        max_upload_mb=int(os.environ.get("JIANXIA_MAX_UPLOAD_MB", "800")),
        max_render_cost=int(os.environ.get("JIANXIA_MAX_RENDER_CLIPS", "54")),
        max_pulse_shots=int(os.environ.get("JIANXIA_MAX_PULSE_SHOTS", "720")),
        torch_device=os.environ.get("JIANXIA_TORCH_DEVICE", "auto"),
        warmup_model=os.environ.get("JIANXIA_WARMUP", "1") not in {"0", "false", "False"},
    )


settings = load_settings()
