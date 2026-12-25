from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .core.config import Settings

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".flv", ".wmv"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac"}


def media_kind_for_suffix(suffix: str) -> str | None:
    suffix = suffix.lower()
    if suffix in IMAGE_EXTS:
        return "image"
    if suffix in VIDEO_EXTS:
        return "video"
    return None


class AssetStore:
    """Small on-disk registry for uploaded and locally scanned assets."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._lock = threading.RLock()
        self._assets: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        path = self.settings.registry_path
        if not path.exists():
            return
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            for item in payload.get("assets", []):
                if Path(item["path"]).exists():
                    self._assets[item["id"]] = item
        except Exception:
            # A damaged registry is recoverable: start clean rather than break startup.
            self._assets = {}

    def _save(self) -> None:
        self.settings.ensure_dirs()
        tmp = self.settings.registry_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"assets": list(self._assets.values())}, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.settings.registry_path)

    def add_record(self, record: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._assets[record["id"]] = record
            self._save()
        return record

    def get(self, asset_id: str) -> dict[str, Any] | None:
        with self._lock:
            item = self._assets.get(asset_id)
            if item and Path(item["path"]).exists():
                return dict(item)
            return None

    def many(self, ids: list[str]) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for asset_id in ids:
            item = self.get(asset_id)
            if item:
                result.append(item)
        return result

    def list(self, kind: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            items = [dict(v) for v in self._assets.values() if Path(v["path"]).exists()]
        if kind:
            if kind == "audio":
                items = [i for i in items if i.get("kind") == "audio"]
            elif kind in {"image", "video"}:
                items = [i for i in items if i.get("kind") == kind]
            else:
                items = [i for i in items if i.get("kind") in {"image", "video"}]
        return sorted(items, key=lambda i: i.get("created_at", 0), reverse=True)

    def remove(self, asset_id: str) -> bool:
        with self._lock:
            item = self._assets.pop(asset_id, None)
            if item:
                self._save()
            return bool(item)

    def relocate_path(self, old: Path, new: Path) -> None:
        """Keep registry identity valid when a generated deliverable is moved to its dated folder."""
        with self._lock:
            changed = False
            try: old_resolved = old.resolve()
            except OSError: old_resolved = old
            for item in self._assets.values():
                try: same = Path(item.get("path", "")).resolve() == old_resolved
                except OSError: same = False
                if same:
                    item["path"] = str(new.resolve()); item["filename"] = new.name; changed = True
            if changed: self._save()

    def new_id(self, prefix: str = "") -> str:
        return f"{prefix}{uuid.uuid4().hex[:12]}"

    def audio_path(self, asset_id: str) -> Path:
        item = self.get(asset_id)
        if not item or item.get("kind") != "audio":
            raise KeyError(f"audio asset not found: {asset_id}")
        return Path(item["path"])

    def relative_or_absolute(self, path: Path) -> str:
        return str(path.resolve())

    def register_uploaded_audio(self, filename: str, ext: str, tmp_path: Path, size: int) -> dict[str, Any]:
        asset_id = self.new_id("aud_")
        target = self.settings.uploads_dir / "audio" / f"{asset_id}{ext.lower()}"
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path.replace(target)
        return self.add_record({
            "id": asset_id, "kind": "audio", "filename": filename, "path": str(target),
            "size": size, "source": "upload", "created_at": time.time(),
        })

    def register_uploaded_media(self, filename: str, kind: str, ext: str, tmp_path: Path, size: int) -> dict[str, Any]:
        asset_id = self.new_id("med_")
        target = self.settings.uploads_dir / "media" / f"{asset_id}{ext.lower()}"
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path.replace(target)
        return self.add_record({
            "id": asset_id, "kind": kind, "filename": filename, "path": str(target),
            "size": size, "source": "upload", "created_at": time.time(),
        })

    def register_local_media(self, path: Path, kind: str, source: str = "local") -> dict[str, Any]:
        resolved = path.resolve()
        existing = self.get(self._local_id(resolved))
        if existing:
            return existing
        stat = resolved.stat()
        return self.add_record({
            "id": self._local_id(resolved), "kind": kind, "filename": resolved.name,
            "path": str(resolved), "size": stat.st_size, "source": source,
            "created_at": time.time(),
        })

    @staticmethod
    def _local_id(path: Path) -> str:
        digest = hashlib.sha1(str(path).lower().encode("utf-8")).hexdigest()[:12]
        return f"loc_{digest}"
