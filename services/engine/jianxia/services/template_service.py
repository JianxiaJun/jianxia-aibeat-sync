"""Open frame-accurate template-card engine. Built-in skeleton reconstructed from the reference pacing."""
from __future__ import annotations

import json
import time
import uuid
import shutil
import subprocess
import cv2
import numpy as np
from pathlib import Path
from typing import Any, Callable

from ..assets import AssetStore
from ..core.config import Settings
from ..schemas.api import RenderRequest
from ..render.timeline import plan_timeline
from ..core.output_paths import output_url

# 20 editable replacement slots, total 470 frames = 15.6667 s @30fps.
DEFAULT_FRAMES = [75, 57, 57, 57, 15, 13, 14, 15, 13, 14, 15, 13, 14, 15, 13, 14, 15, 13, 14, 14]


class TemplateService:
    def __init__(self, settings: Settings, store: AssetStore, renderer: Any):
        self.settings, self.store, self.renderer = settings, store, renderer
        self.import_dir = settings.data_dir / "templates" / "imports"
        self.import_dir.mkdir(parents=True, exist_ok=True)
        self.imported: dict[str, dict[str, Any]] = {}
        for path in self.import_dir.glob("*.json"):
            try:
                item = json.loads(path.read_text(encoding="utf-8"))
                self.imported[item["id"]] = item
            except Exception:
                pass

    def catalog(self) -> list[dict[str, Any]]:
        builtin = {"id": "first_memory_vertical", "name": "最初的记忆 · 竖屏卡点", "width": 1080, "height": 1920, "fps": 30, "frames": DEFAULT_FRAMES, "total_frames": sum(DEFAULT_FRAMES), "slots": len(DEFAULT_FRAMES), "description": "前4镜慢铺陈，后16镜0.4–0.5秒快切；固定槽位可逐镜替换素材。", "source": "builtin"}
        return [builtin] + [{"id": v["id"], "name": v["name"], "width": v.get("width", 1080), "height": v.get("height", 1920), "fps": v.get("fps", 30), "frames": v["frames"], "total_frames": sum(v["frames"]), "slots": len(v["frames"]), "source": v.get("source", "saved"), "original_video_id": v.get("original_video_id"), "cover_asset_id": v.get("cover_asset_id"), "description": ("从成品视频拆分并二次编辑" if v.get("source") == "imported" else "用户保存的模板 · 可重复使用")} for v in self.imported.values()]

    def save_template(self, req: Any) -> dict[str, Any]:
        frames = [int(f) for f in req.frames]
        if any(f < 1 or f > 900 for f in frames): raise ValueError("槽位帧数必须在1到900之间")
        tid = "usr_" + uuid.uuid4().hex[:10]
        item = {"id": tid, "name": req.name.strip(), "width": 1080, "height": 1920, "fps": 30, "frames": frames, "slot_motions": dict(req.slot_motions), "slot_transitions": dict(req.slot_transitions), "slot_transition_frames": dict(req.slot_transition_frames), "slot_motion_strength": dict(req.slot_motion_strength), "slot_motion_easing": dict(req.slot_motion_easing), "cover_asset_id": req.cover_asset_id, "source": "saved"}
        self.imported[tid] = item
        (self.import_dir / f"{tid}.json").write_text(json.dumps(item, ensure_ascii=False, indent=2), encoding="utf-8")
        return item

    def copy_template(self, template_id: str) -> dict[str, Any]:
        src = self.get_template(template_id)
        tid = "usr_" + uuid.uuid4().hex[:10]
        item = {**src, "id": tid, "name": src["name"] + " · 副本", "source": "saved", "original_video_id": None}
        self.imported[tid] = item
        (self.import_dir / f"{tid}.json").write_text(json.dumps(item, ensure_ascii=False, indent=2), encoding="utf-8")
        return item

    def import_descriptor(self, data: dict[str, Any]) -> dict[str, Any]:
        if data.get("format") != "jianxia-template-v1": raise ValueError("不是剑侠模板JSON（需要 jianxia-template-v1）")
        frames = [int(s.get("duration_frames", 0)) for s in data.get("slots", [])]
        if not frames or len(frames) > 80 or any(f < 1 or f > 900 for f in frames): raise ValueError("模板槽位帧数无效")
        tid = "usr_" + uuid.uuid4().hex[:10]
        item = {"id": tid, "name": (str(data.get("name") or "导入模板") + " · 导入")[:80], "width": 1080, "height": 1920, "fps": 30, "frames": frames, "slot_motions": {int(k): str(v) for k, v in (data.get("slot_motions") or {}).items()}, "slot_transitions": {int(k): str(v) for k, v in (data.get("slot_transitions") or {}).items()}, "source": "saved", "original_video_id": None}
        self.imported[tid] = item
        (self.import_dir / f"{tid}.json").write_text(json.dumps(item, ensure_ascii=False, indent=2), encoding="utf-8")
        return item

    def rename_template(self, template_id: str, name: str) -> dict[str, Any]:
        if template_id not in self.imported: raise ValueError("内置模板不可重命名，请另存为我的模板")
        item = self.imported[template_id]; item["name"] = name.strip()
        (self.import_dir / f"{template_id}.json").write_text(json.dumps(item, ensure_ascii=False, indent=2), encoding="utf-8")
        return item

    def delete_template(self, template_id: str) -> dict[str, Any]:
        if template_id not in self.imported: raise ValueError("内置模板不可删除")
        self.imported.pop(template_id, None)
        (self.import_dir / f"{template_id}.json").unlink(missing_ok=True)
        return {"deleted": template_id}

    def get_template(self, template_id: str) -> dict[str, Any]:
        if template_id in self.imported: return self.imported[template_id]
        if template_id == "first_memory_vertical":
            return {"id": template_id, "name": "最初的记忆 · 竖屏卡点", "frames": DEFAULT_FRAMES, "original_video_id": None}
        raise ValueError("找不到模板")

    def import_video(self, video_id: str) -> dict[str, Any]:
        """Split a finished hard-cut video into frame-accurate editable slots, retaining original clips."""
        rec = self.store.get(video_id)
        if not rec or rec.get("kind") != "video": raise ValueError("请选择可用的成品视频")
        path = Path(rec["path"])
        cap = cv2.VideoCapture(str(path))
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
        total = int(round(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0))
        if total < 2: raise ValueError("无法读取视频帧数")
        w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1080), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 1920)
        cuts = [0]; prev = None; index = 0; min_gap = max(6, int(fps * 0.2))
        while True:
            ok, frame = cap.read()
            if not ok: break
            small = cv2.resize(frame, (96, max(54, int(96 * h / max(1, w)))), interpolation=cv2.INTER_AREA)
            hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [32, 16], [0, 180, 0, 256]); cv2.normalize(hist, hist)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
            if prev is not None and index - cuts[-1] >= min_gap:
                hd = float(cv2.compareHist(prev[0], hist, cv2.HISTCMP_BHATTACHARYYA))
                pixel = float(np.mean(np.abs(gray - prev[1])) / 255.0)
                # A hard cut changes both colour distribution and structure decisively.
                if hd > 0.38 and pixel > 0.095:
                    cuts.append(index)
            prev = (hist, gray); index += 1
        cap.release()
        frames_actual = index or total
        cuts.append(frames_actual)
        frames = [cuts[i + 1] - cuts[i] for i in range(len(cuts) - 1)]
        # Guard against over-segmentation of long videos: keep all for normal clips, max 80 slots for engine budget.
        if len(frames) > 80:
            frames = [sum(frames)]; cuts = [0, frames_actual]
        template_id = "imp_" + uuid.uuid4().hex[:10]
        item = {"id": template_id, "name": f"成品拆分 · {rec['filename']}", "width": w, "height": h, "fps": 30, "frames": frames, "original_video_id": video_id, "original_filename": rec["filename"], "source": "imported", "cuts": cuts[:-1]}
        audio_path = self.import_dir / f"{template_id}.wav"
        ffmpeg = shutil.which(self.settings.ffmpeg_bin) or self.settings.ffmpeg_bin
        probe = subprocess.run([shutil.which(self.settings.ffprobe_bin) or self.settings.ffprobe_bin, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=index", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
        if probe.stdout.strip():
            made = subprocess.run([ffmpeg, "-hide_banner", "-y", "-loglevel", "error", "-i", str(path), "-vn", "-c:a", "pcm_s16le", "-ar", "44100", "-ac", "2", str(audio_path)], capture_output=True)
            if made.returncode == 0 and audio_path.exists():
                aid = "tplaudio_" + template_id[4:]
                self.store.add_record({"id": aid, "kind": "audio", "filename": f"原声 · {rec['filename']}", "path": str(audio_path), "size": audio_path.stat().st_size, "source": "local", "created_at": time.time()})
                item["original_audio_id"] = aid
        self.imported[template_id] = item
        (self.import_dir / f"{template_id}.json").write_text(json.dumps(item, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"template": item, "slots": [{"index": i + 1, "start_frame": cuts[i], "duration_frames": frames[i], "binding": video_id, "start_frame_source": cuts[i]} for i in range(len(frames))]}

    def export_template(self, template_id: str) -> dict[str, Any]:
        item = self.get_template(template_id)
        fr = item["frames"]
        return {"format": "jianxia-template-v1", "version": 1, "name": item["name"], "source": item.get("source", "builtin"), "original_video_id": item.get("original_video_id"), "canvas": {"width": item.get("width", 1080), "height": item.get("height", 1920), "fps": item.get("fps", 30)}, "duration_frames": sum(fr), "slots": [{"id": f"s{i+1:02d}", "index": i + 1, "start_frame": sum(fr[:i]), "duration_frames": f, "fit": "cover", "source_start_frame": item.get("cuts", [0] * len(fr))[i] if item.get("source") == "imported" else 0, "transition_in": {"type": "none", "frames": 0}} for i, f in enumerate(fr)]}

    def generate(self, job_id: str, report: Callable[[float, str, str], None], req: Any, cancel_check: Callable[[], bool]) -> dict[str, Any]:
        template = self.get_template(req.template_id)
        frames = req.duration_frames or template["frames"]
        if len(frames) < 1 or len(frames) > 80 or any(f < 1 or f > 900 for f in frames): raise ValueError("模板槽位帧数无效")
        fps, duration = 30, sum(frames) / 30.0
        media = self.store.many(req.media_ids)
        if len(media) != len(req.media_ids): raise ValueError("有素材已失效，请重新选择")
        times, cursor = [], 0
        for f in frames[:-1]:
            cursor += f
            times.append({"t": cursor / fps, "strength": 0.9})
        plan = plan_timeline(times, duration=duration, threshold=0.5, offset=0, transition="none", transition_duration=0.03, fps=fps, seed=1, max_clips=80, rhythm_mode="strength")
        plan.update({"hard_cut": True, "stage_label": "模板卡点 · 逐槽硬切", "strategy": "template", "template_id": req.template_id})
        order = []
        assignments = {int(k): str(v) for k, v in (req.slot_assignments or {}).items()}
        starts = {int(k): int(v) for k, v in (req.slot_starts or {}).items()}
        original_id = template.get("original_video_id")
        for i in range(len(frames)):
            slot_index = i + 1
            if slot_index in assignments:
                asset = self.store.get(assignments[slot_index])
                if not asset or asset.get("kind") not in {"image", "video"}:
                    raise ValueError(f"第 {slot_index} 槽绑定的素材已失效，请重新指定")
                asset = dict(asset)
            elif original_id:
                asset = dict(self.store.get(original_id) or {})
                if not asset: raise ValueError("导入模板的原片已失效")
            else:
                asset = dict(media[i % len(media)])
            if original_id and asset.get("id") == original_id and slot_index not in starts:
                start_frame = template.get("cuts", [0] * len(frames))[i] if i < len(template.get("cuts", [])) else 0
            else:
                start_frame = max(0, starts.get(slot_index, 0))
            asset["source_start"] = start_frame / fps
            motions = {int(k): str(v) for k, v in (req.slot_motions or template.get("slot_motions") or {}).items()}
            strengths = {int(k): float(v) for k, v in (req.slot_motion_strength or template.get("slot_motion_strength") or {}).items()}
            easings = {int(k): str(v) for k, v in (req.slot_motion_easing or template.get("slot_motion_easing") or {}).items()}
            asset["motion"] = motions.get(slot_index, "none")
            asset["motion_strength"] = max(0.01, min(0.5, strengths.get(slot_index, 0.16 if asset["motion"] == "quick_push" else 0.045 if asset["motion"] == "breath" else 0.09)))
            asset["motion_easing"] = easings.get(slot_index, "linear")
            order.append(asset)
        transition_map = {"fade": "fade", "dissolve": "dissolve", "fadewhite": "fadewhite", "zoom": "zoomin", "slideleft": "slideleft", "slideright": "slideright", "wipeleft": "wipeleft"}
        requested = {int(k): str(v) for k, v in (req.slot_transitions or template.get("slot_transitions") or {}).items()}
        tframes = {int(k): int(v) for k, v in (req.slot_transition_frames or template.get("slot_transition_frames") or {}).items()}
        boundaries = [0.0]; cursor = 0.0
        for f in frames:
            cursor += f / fps
            boundaries.append(round(cursor, 6))
        intervals = [f / fps for f in frames]
        clips = list(intervals)
        transitions = []
        for j in range(1, len(frames)):
            name = requested.get(j + 1, "none")
            effect = transition_map.get(name, "none")
            maxf = max(0, min(frames[j - 1], frames[j]) // 3)
            dur = max(0, min(tframes.get(j + 1, 6), maxf)) / fps if effect != "none" else 0.0
            if dur > 0:
                clips[j - 1] += dur
            transitions.append({"boundary_index": j, "at": boundaries[j], "requested": name, "effect": effect, "duration": round(dur, 6)})
        plan.update({"boundaries": boundaries[:-1], "intervals": intervals, "clip_durations": clips, "transitions": transitions, "duration": duration, "hard_cut": not any(t["duration"] > 0 for t in transitions), "stage_label": "模板卡点 · 逐槽动态编排", "pulse_transition_mode": "template"})
        kinds = {m.get("kind") for m in media}
        render_mode = "mixed" if len(kinds) > 1 else ("image" if "image" in kinds else "video")
        tw, th = template.get("width", 1080), template.get("height", 1920)
        aspect = "portrait" if th >= tw else "landscape"
        audio_id = req.audio_id
        if req.audio_start_seconds > 0:
            source_audio = self.store.get(audio_id)
            if not source_audio: raise ValueError("找不到所选音乐")
            wav = self.settings.jobs_dir / job_id / "work" / "template-audio.wav"
            wav.parent.mkdir(parents=True, exist_ok=True)
            ffmpeg = shutil.which(self.settings.ffmpeg_bin) or self.settings.ffmpeg_bin
            made = subprocess.run([ffmpeg, "-hide_banner", "-y", "-loglevel", "error", "-ss", f"{req.audio_start_seconds:.3f}", "-i", str(source_audio["path"]), "-t", f"{duration:.4f}", "-vn", "-c:a", "pcm_s16le", "-ar", "44100", "-ac", "2", str(wav)], capture_output=True)
            if made.returncode != 0 or not wav.exists(): raise ValueError("音乐起始时间超出范围或转码失败")
            audio_id = "tpltrim_" + uuid.uuid4().hex[:12]
            self.store.add_record({"id": audio_id, "kind": "audio", "filename": f"模板音乐起点 {req.audio_start_seconds:.2f}s.wav", "path": str(wav), "size": wav.stat().st_size, "source": "local", "created_at": time.time()})
        render_req = RenderRequest(audio_id=audio_id, media_ids=req.media_ids, mode=render_mode, aspect=aspect, fps=int(fps), transition="none", transition_duration=0.03, threshold=0.5, beat_offset=0, lut=req.lut, sort="queue", detect_mode="beat", seed=1, beat_preset="custom", rhythm_mode="pulse", pulse_step=1, pulse_transition_mode="hard", fx_mode=req.fx_mode, fx_intensity=req.fx_intensity, fx_direction=req.fx_direction)
        result = self.renderer.render(job_id, report, render_req, cancel_check=cancel_check, direction={"plan": plan, "order": order}, output_mode="template")
        result.update({"kind": "template", "template_id": req.template_id, "template_name": template.get("name", "模板"), "fill_strategy": req.fill_strategy, "audio_start_seconds": req.audio_start_seconds, "template_slots": [{"index": i + 1, "start_frame": sum(frames[:i]), "duration_frames": f, "filename": order[i]["filename"], "asset_id": order[i]["id"], "kind": order[i].get("kind"), "source_start_frame": round(order[i].get("source_start", 0) * fps)} for i, f in enumerate(frames)], "template_total_frames": sum(frames), "slot_count": len(frames)})
        # Also export a self-contained open template descriptor alongside the MP4.
        descriptor = self.export_template(req.template_id)
        descriptor["bound_media"] = [{"slot": i + 1, "filename": order[i]["filename"]} for i in range(len(frames))]
        (self.settings.jobs_dir / job_id / "work" / "bound-template.json").write_text(json.dumps(descriptor, ensure_ascii=False, indent=2), encoding="utf-8")
        video_path = self.settings.outputs_dir / Path(result["output_relpath"])
        target = video_path.parent / video_path.with_suffix(".jianxia-template.json").name
        target.write_text(json.dumps(descriptor, ensure_ascii=False, indent=2), encoding="utf-8")
        result["template_file"] = output_url(self.settings, target)
        return result
