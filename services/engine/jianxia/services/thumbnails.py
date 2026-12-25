"""Small cached JPEG thumbnails for the media browser and history page."""
from __future__ import annotations

import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageOps


class ThumbnailService:
    def __init__(self, settings: Any):
        self.settings = settings
        self.root = settings.data_dir / "cache" / "thumbnails"
        self.root.mkdir(parents=True, exist_ok=True)
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    def _lock(self, key: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())

    def _encode_image(self, source: Path, dest: Path) -> None:
        with Image.open(source) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((400, 400), Image.Resampling.LANCZOS)
            im.save(dest, "JPEG", quality=76, optimize=True)

    def _encode_video(self, source: Path, dest: Path) -> None:
        cap = cv2.VideoCapture(str(source))
        frame = None
        try:
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
            total = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            if total > 1:
                cap.set(cv2.CAP_PROP_POS_FRAMES, min(int(fps * 0.35), max(0, int(total * 0.12))))
            ok, img = cap.read()
            if not ok or img is None:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, img = cap.read()
            if ok and img is not None:
                frame = img
        finally:
            cap.release()
        if frame is not None:
            h, w = frame.shape[:2]
            scale = min(1.0, 400.0 / max(h, w))
            if scale < 1.0:
                frame = cv2.resize(frame, (max(1, round(w * scale)), max(1, round(h * scale))), interpolation=cv2.INTER_AREA)
            ok, encoded = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 76])
            if ok:
                encoded.tofile(str(dest))
                return
        ffmpeg = shutil.which(self.settings.ffmpeg_bin) or self.settings.ffmpeg_bin
        made = subprocess.run([ffmpeg, "-hide_banner", "-y", "-loglevel", "error", "-ss", "0.25", "-i", str(source), "-frames:v", "1", "-vf", "scale='min(400,iw)':-2", "-q:v", "5", str(dest)], capture_output=True)
        if made.returncode != 0 or not dest.exists():
            raise ValueError("无法为该素材生成缩略图")

    def _cached(self, cache_id: str, source: Path, kind: str) -> Path:
        dest = self.root / f"{kind}_{cache_id}.jpg"
        if dest.exists() and dest.stat().st_size > 0:
            return dest
        with self._lock(str(dest)):
            if dest.exists() and dest.stat().st_size > 0:
                return dest
            tmp = dest.with_suffix(".tmp.jpg")
            try:
                if kind == "image":
                    self._encode_image(source, tmp)
                else:
                    self._encode_video(source, tmp)
                os.replace(tmp, dest)
            finally:
                tmp.unlink(missing_ok=True)
        return dest

    def for_asset(self, record: dict[str, Any]) -> Path:
        kind = record.get("kind")
        if kind not in {"image", "video"}:
            raise ValueError("该类型没有图像缩略图")
        source = Path(record["path"])
        if not source.exists():
            raise FileNotFoundError("素材文件不存在")
        safe = "".join(c for c in str(record["id"]) if c.isalnum() or c in "_-")
        return self._cached(safe, source, kind)

    def for_job(self, job: dict[str, Any]) -> Path:
        if job.get("status") != "succeeded" or not isinstance(job.get("result"), dict):
            raise ValueError("任务没有可预览的成片")
        from ..core.output_paths import resolve_output
        filename = job["result"].get("filename")
        source_video = resolve_output(self.settings, job["result"])
        if not filename or source_video.suffix.lower() not in {".mp4", ".mov", ".mkv", ".webm"}:
            raise ValueError("该任务没有视频成片")
        source = source_video
        if not source.exists():
            raise FileNotFoundError("成片文件不存在")
        safe = "".join(c for c in str(job.get("id", "job")) if c.isalnum() or c in "_-")
        return self._cached(safe, source, "job")
