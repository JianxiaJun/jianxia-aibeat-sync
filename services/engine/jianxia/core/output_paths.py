"""Categorised delivery folders: outputs/<模式>/<模式-YYYY-MM-DD>/..."""
from __future__ import annotations

import json
import os
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

MODE_FOLDERS = {
    "render": "卡点创作", "template": "模板卡点", "reframe": "画幅重构",
    "vocal": "人声分离", "scene-split": "镜头分割", "audio-tool": "音频工具箱",
}


def mode_day_dir(settings: Any, kind: str, at: float | datetime | None = None) -> Path:
    label = MODE_FOLDERS.get(kind, "其它成品")
    when = at if isinstance(at, datetime) else datetime.fromtimestamp(at if isinstance(at, (int, float)) else time.time())
    day = when.strftime("%Y-%m-%d")
    folder = settings.outputs_dir / label / f"{label}-{day}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def output_relpath(settings: Any, path: Path) -> str:
    return path.resolve().relative_to(settings.outputs_dir.resolve()).as_posix()


def output_url(settings: Any, path: Path) -> str:
    return "/outputs/" + quote(output_relpath(settings, path), safe="/")


def resolve_output(settings: Any, result: dict[str, Any]) -> Path:
    rel = result.get("output_relpath")
    if rel:
        return settings.outputs_dir / Path(str(rel))
    url = str(result.get("video_url") or "")
    if url.startswith("/outputs/"):
        return settings.outputs_dir / Path(unquote(url[len("/outputs/"):]))
    return settings.outputs_dir / Path(str(result.get("filename") or "")).name


def _output_path_from_url(settings: Any, url: Any) -> Path | None:
    text = str(url or "")
    if not text.startswith("/outputs/"):
        return None
    return settings.outputs_dir / Path(unquote(text[len("/outputs/"):]))


def job_output_missing(settings: Any, job: dict[str, Any]) -> bool:
    """True when a succeeded task's delivered files are no longer on disk."""
    if job.get("status") != "succeeded":
        return False
    result = job.get("result")
    if not isinstance(result, dict):
        return False
    kind = str(job.get("kind") or "")
    paths: list[Path] = []
    if kind in {"render", "template", "reframe"}:
        paths.append(resolve_output(settings, result))
    elif kind == "vocal":
        for key in ("vocals", "accompaniment"):
            item = result.get(key) if isinstance(result.get(key), dict) else {}
            path = _output_path_from_url(settings, item.get("url"))
            if path is not None:
                paths.append(path)
        for segment in result.get("segments") or []:
            if not isinstance(segment, dict):
                continue
            for key in ("vocals", "accompaniment"):
                item = segment.get(key) if isinstance(segment.get(key), dict) else {}
                path = _output_path_from_url(settings, item.get("url"))
                if path is not None:
                    paths.append(path)
    elif kind == "audio-tool":
        for item in result.get("outputs") or []:
            if isinstance(item, dict):
                path = _output_path_from_url(settings, item.get("url"))
                if path is not None:
                    paths.append(path)
    elif kind == "scene-split":
        for video in result.get("inputs") or []:
            if not isinstance(video, dict):
                continue
            for clip in video.get("scenes") or []:
                if isinstance(clip, dict):
                    path = _output_path_from_url(settings, clip.get("url"))
                    if path is not None:
                        paths.append(path)
    if not paths:
        return False
    return any(not path.is_file() for path in paths)


def migrate_legacy_video_outputs(settings: Any, store: Any) -> int:
    """Relocate old flat video deliverables and rewrite task records; audio-only legacy URLs remain valid."""
    moved = 0
    for path in settings.jobs_dir.glob("*.json"):
        try:
            job = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(job, dict):
            continue
        kind = job.get("kind")
        result = job.get("result")
        if kind not in {"render", "template", "reframe"} or job.get("status") != "succeeded" or not isinstance(result, dict):
            continue
        label = MODE_FOLDERS[kind]
        existing_rel = str(result.get("output_relpath") or "")
        if existing_rel.startswith(label + "/"):
            continue
        old_url = str(result.get("video_url") or "")
        if not old_url.startswith("/outputs/"):
            continue
        old = settings.outputs_dir / Path(unquote(old_url[len("/outputs/"):]))
        if not old.is_file():
            continue
        target = mode_day_dir(settings, kind, job.get("created_at")) / old.name
        if old.resolve() == target.resolve():
            continue
        if not target.exists():
            # Non-destructive migration: categorised delivery is a second link (or verified copy).
            # The original file stays as a compatibility fallback for old URLs/references.
            try:
                os.link(old, target)
            except OSError:
                shutil.copy2(old, target)
        if not target.exists() or target.stat().st_size != old.stat().st_size:
            raise OSError(f"成片归类校验失败：{old.name}")
        store.relocate_path(old, target)
        result["filename"] = target.name
        result["output_relpath"] = output_relpath(settings, target)
        result["output_folder"] = f"{label}/{label}-{datetime.fromtimestamp(job.get('created_at', time.time())).strftime('%Y-%m-%d')}"
        result["video_url"] = output_url(settings, target)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
        moved += 1
    return moved
