"""Folder-first media library. Files on disk are the source of truth; assets.json is only a compatibility cache."""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from ..assets import AUDIO_EXTS, IMAGE_EXTS, VIDEO_EXTS, AssetStore
from ..core.config import Settings

CATEGORIES = {"video": "视频", "audio": "音乐", "image": "图片"}


def kind_for(path: Path) -> str | None:
    ext = path.suffix.lower()
    if ext in VIDEO_EXTS: return "video"
    if ext in AUDIO_EXTS: return "audio"
    if ext in IMAGE_EXTS: return "image"
    return None


class LibraryService:
    def __init__(self, settings: Settings, store: AssetStore):
        self.settings, self.store = settings, store
        self.config_path = settings.data_dir / "library-config.json"
        self._lock = threading.RLock()
        self.last_scan: dict[str, Any] = {"at": None, "items": [], "counts": {"video": 0, "audio": 0, "image": 0}, "errors": []}
        self.config = self._load()
        self.ensure_layout()

    def _migrate_legacy_uploads(self) -> None:
        """Expose legacy uploads in category folders via same-volume hardlinks, keeping old references valid."""
        root = Path(self.config["root"])
        for rec in self.store.list():
            if rec.get("kind") not in CATEGORIES or rec.get("source") != "upload":
                continue
            src = Path(rec.get("path", ""))
            if not src.is_file(): continue
            category = root / CATEGORIES[rec["kind"]]
            name = Path(rec.get("filename") or src.name).name
            target = category / name
            suffix = "".join(Path(name).suffixes); stem = name[:-len(suffix)] if suffix else name
            counter = 1
            while target.exists():
                try:
                    if os.path.samefile(src, target): break
                except OSError:
                    pass
                target = category / f"{stem} ({counter}){suffix}"; counter += 1
            if target.exists():
                continue
            try: os.link(src, target)
            except OSError:
                try: shutil.copy2(src, target)
                except OSError: pass

    def _load(self) -> dict[str, Any]:
        default = {"root": str((self.settings.data_dir / "library").resolve()), "external": [], "auto_refresh": True}
        if self.config_path.exists():
            try:
                data = json.loads(self.config_path.read_text(encoding="utf-8"))
                default.update({"root": str(data.get("root") or default["root"]), "external": list(data.get("external") or []), "auto_refresh": bool(data.get("auto_refresh", True))})
            except Exception:
                pass
        return default

    def _save(self) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.config_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.config, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.config_path)

    def ensure_layout(self) -> None:
        root = Path(self.config["root"])
        for folder in CATEGORIES.values():
            (root / folder).mkdir(parents=True, exist_ok=True)

    def public_config(self) -> dict[str, Any]:
        self.ensure_layout()
        root = Path(self.config["root"])
        return {"root": str(root), "categories": {k: str(root / v) for k, v in CATEGORIES.items()}, "external": [dict(x) for x in self.config["external"]], "auto_refresh": self.config.get("auto_refresh", True)}

    def update_config(self, body: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            if "root" in body and body["root"]:
                root = Path(str(body["root"]).strip()).expanduser()
                if not root.is_absolute(): raise ValueError("素材库路径必须是绝对路径")
                try:
                    root.mkdir(parents=True, exist_ok=True)
                except OSError as exc:
                    raise ValueError(f"无法创建或访问素材库目录：{exc}") from exc
                if not root.is_dir(): raise ValueError("素材库路径不是文件夹")
                self.config["root"] = str(root.resolve())
            if "auto_refresh" in body:
                self.config["auto_refresh"] = bool(body["auto_refresh"])
            self.ensure_layout()
            self._save()
        return self.public_config()

    def add_external(self, name: str, path: str, recursive: bool = True) -> dict[str, Any]:
        raw = (path or "").strip().strip('"')
        if not raw: raise ValueError("请输入要识别的目录路径")
        folder = Path(raw).expanduser()
        if not folder.is_absolute(): raise ValueError("识别目录必须是绝对路径")
        try: folder = folder.resolve()
        except OSError as exc: raise ValueError(f"路径无效：{exc}") from exc
        if not folder.is_dir(): raise ValueError("目录不存在或不可访问")
        with self._lock:
            if any(Path(x["path"]).resolve() == folder for x in self.config["external"]):
                raise ValueError("这个目录已在识别列表中")
            item = {"id": "ext_" + uuid.uuid4().hex[:8], "name": (name or folder.name or str(folder))[:60], "path": str(folder), "enabled": True, "recursive": bool(recursive), "readonly": True}
            self.config["external"].append(item); self._save()
        return item

    def update_external(self, ext_id: str, body: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            item = next((x for x in self.config["external"] if x["id"] == ext_id), None)
            if not item: raise ValueError("找不到识别目录")
            if "name" in body and str(body["name"]).strip(): item["name"] = str(body["name"]).strip()[:60]
            if "enabled" in body: item["enabled"] = bool(body["enabled"])
            if "recursive" in body: item["recursive"] = bool(body["recursive"])
            self._save()
            return dict(item)

    def remove_external(self, ext_id: str) -> dict[str, Any]:
        with self._lock:
            before = len(self.config["external"])
            self.config["external"] = [x for x in self.config["external"] if x["id"] != ext_id]
            if len(self.config["external"]) == before: raise ValueError("找不到识别目录")
            self._save()
        return {"removed": ext_id}

    def _collect(self, root: Path, recursive: bool, root_id: str, root_name: str, managed: bool, errors: list[str]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        if not root.exists():
            errors.append(f"{root_name}：目录不存在（{root}）")
            return items
        try:
            if recursive: walker = os.walk(root, followlinks=False)
            else: walker = [(str(root), [], os.listdir(root))]
            for folder, dirs, files in walker:
                dirs[:] = [d for d in dirs if not d.startswith(".") and not d.startswith("$")]
                for name in files:
                    if name.startswith(".") or name.startswith("~$") or name.endswith((".part", ".tmp", ".tmp.jpg")): continue
                    path = Path(folder) / name
                    kind = kind_for(path)
                    if not kind: continue
                    try:
                        stat = path.stat()
                        if stat.st_size <= 0: continue
                        rec = self.store.register_local_media(path, kind, source="library" if managed else "external")
                        rel = str(path.relative_to(root)).replace("\\", "/")
                        items.append({"id": rec["id"], "kind": kind, "filename": rec["filename"], "size": stat.st_size, "duration": rec.get("duration"), "created_at": stat.st_mtime, "source": rec.get("source", "library"), "path": str(path), "relative_path": rel, "folder": path.parent.name, "root_id": root_id, "root_name": root_name, "managed": managed})
                    except OSError as exc:
                        errors.append(f"{name}：{exc}")
        except OSError as exc:
            errors.append(f"{root_name}：无法读取目录（{exc}）")
        return items

    def scan(self) -> dict[str, Any]:
        with self._lock:
            self.ensure_layout()
            errors: list[str] = []
            all_items: list[dict[str, Any]] = []
            root = Path(self.config["root"])
            for kind, folder in CATEGORIES.items():
                all_items.extend(self._collect(root / folder, True, f"managed-{kind}", f"默认素材库/{folder}", True, errors))
            for ext in self.config["external"]:
                if ext.get("enabled", True):
                    all_items.extend(self._collect(Path(ext["path"]), bool(ext.get("recursive", True)), ext["id"], ext["name"], False, errors))
            all_items.sort(key=lambda x: x.get("created_at") or 0, reverse=True)
            counts = {k: sum(1 for x in all_items if x["kind"] == k) for k in CATEGORIES}
            self.last_scan = {"at": time.time(), "items": all_items, "counts": counts, "errors": errors, "total": len(all_items)}
            public = {k: v for k, v in self.last_scan.items() if k != "items"}
            return {**public, "config": self.public_config(), "items": all_items}

    def import_files(self, uploads: list[tuple[str, Any]]) -> dict[str, Any]:
        """Save browser-dropped files atomically into the correct managed category folder."""
        self.ensure_layout()
        root = Path(self.config["root"])
        imported, rejected = [], []
        for original_name, stream in uploads:
            name = Path(original_name or "unnamed").name.strip()
            kind = kind_for(Path(name))
            if not kind:
                rejected.append({"filename": name, "reason": "不支持的素材格式"}); continue
            target_dir = root / CATEGORIES[kind]
            target_dir.mkdir(parents=True, exist_ok=True)
            target = target_dir / name
            suffix = "".join(Path(name).suffixes)
            stem = name[:-len(suffix)] if suffix else name
            counter = 1
            while target.exists(): target = target_dir / f"{stem} ({counter}){suffix}"; counter += 1
            tmp = target_dir / f".{uuid.uuid4().hex}.part"
            try:
                with tmp.open("wb") as out:
                    while True:
                        chunk = stream.read(1024 * 1024)
                        if not chunk: break
                        out.write(chunk)
                os.replace(tmp, target)
                rec = self.store.register_local_media(target, kind, source="library-import")
                stat = target.stat()
                imported.append({"id": rec["id"], "kind": kind, "filename": target.name, "size": stat.st_size, "folder": CATEGORIES[kind], "path": str(target)})
            except Exception as exc:
                rejected.append({"filename": name, "reason": str(exc)})
            finally:
                tmp.unlink(missing_ok=True)
        return {"imported": imported, "rejected": rejected}
