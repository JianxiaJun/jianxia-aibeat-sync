from __future__ import annotations

import logging
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .api.v1 import router as api_v1
from .assets import AssetStore
from .audio.beat_analyzer import BeatAnalyzer
from .audio.audio_processor import AudioProcessor
from .audio.vocal_separator import VocalSeparator
from .core.config import Settings, load_settings
from .core.device import DeviceManager
from .core.model_fetch import ensure_models
from .jobs.manager import JobManager
from .render.video_renderer import VideoRenderer
from .services.template_service import TemplateService
from .services.thumbnails import ThumbnailService
from .services.library_service import LibraryService
from .core.output_paths import migrate_legacy_video_outputs
from .video.scene_splitter import SceneSplitter
from .video.reframe_service import ReframeService

logging.basicConfig(level=os.environ.get("JIANXIA_LOG_LEVEL", "INFO"), format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
log = logging.getLogger("jianxia")


def create_app(settings_override: Settings | None = None) -> FastAPI:
    settings = settings_override or load_settings()
    settings.ensure_dirs()
    store = AssetStore(settings)
    devices = DeviceManager(settings)
    devices.resolve()
    analyzer = BeatAnalyzer(settings, devices)
    renderer = VideoRenderer(settings, store, analyzer)
    audio_processor = AudioProcessor(settings, store, analyzer)
    vocal = VocalSeparator(settings, store, devices)
    scene_splitter = SceneSplitter(settings, store)
    reframe = ReframeService(settings, store)
    templates = TemplateService(settings, store, renderer)
    thumbnails = ThumbnailService(settings)
    library = LibraryService(settings, store)
    migrate_legacy_video_outputs(settings, store)
    jobs = JobManager(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        log.info("JIANXIA engine %s · data=%s", __version__, settings.data_dir)
        if settings.warmup_model:
            def warm_models() -> None:
                try:
                    ensure_models(settings.models_dir)
                except Exception as exc:  # noqa: BLE001
                    log.warning("Model download skipped: %s", exc)
                if analyzer.model_present:
                    analyzer.warmup()
                try:
                    vocal.warmup()
                except Exception as exc:  # noqa: BLE001
                    log.warning("Demucs warmup skipped: %s", exc)
            threading.Thread(target=warm_models, name="jx-model-warmup", daemon=True).start()
        yield
        jobs.shutdown()

    app = FastAPI(
        title="剑侠AI卡点工具 · Engine API", version=__version__,
        description="Local-first beat analysis and FFmpeg video synthesis service.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.device_manager = devices
    app.state.store = store
    app.state.analyzer = analyzer
    app.state.renderer = renderer
    app.state.audio_processor = audio_processor
    app.state.vocal = vocal
    app.state.scene_splitter = scene_splitter
    app.state.reframe = reframe
    app.state.templates = templates
    app.state.thumbnails = thumbnails
    app.state.library = library
    app.state.jobs = jobs
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:4173", "http://localhost:4173"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_v1, prefix="/api/v1")
    app.mount("/outputs", StaticFiles(directory=str(settings.outputs_dir)), name="outputs")

    if settings.web_dist.exists() and (settings.web_dist / "index.html").exists():
        assets_dir = settings.web_dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="web-assets")

        @app.get("/", include_in_schema=False)
        def index() -> FileResponse:
            return FileResponse(settings.web_dist / "index.html")

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa_fallback(full_path: str) -> Any:
            candidate = (settings.web_dist / full_path).resolve()
            try:
                candidate.relative_to(settings.web_dist.resolve())
                if candidate.is_file():
                    return FileResponse(candidate)
            except ValueError:
                pass
            return FileResponse(settings.web_dist / "index.html")
    else:
        @app.get("/", include_in_schema=False)
        def dev_root() -> dict[str, Any]:
            return {"name": "剑侠AI卡点工具", "version": __version__, "message": "前端尚未构建：请运行 npm run dev:web（开发）或 npm run build:web（由引擎托管）"}

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    s = app.state.settings
    uvicorn.run("jianxia.main:app", host=s.host, port=s.port, log_level="info")
