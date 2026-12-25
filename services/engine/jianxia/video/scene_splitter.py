from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

from ..assets import AssetStore
from ..core.config import Settings
from ..core.output_paths import mode_day_dir, output_url
from ..jobs.manager import TaskCancelled
from ..schemas.features import SceneClipOut, SceneSplitRequest, SceneSplitResult, SceneVideoResult

Progress = Callable[[float, str, str], None]


class SceneSplitError(RuntimeError):
    pass


class SceneSplitter:
    """PySceneDetect ContentDetector + frame-accurate FFmpeg re-encode per scene."""

    def __init__(self, settings: Settings, store: AssetStore):
        self.settings = settings
        self.store = store

    def split(self, job_id: str, report: Progress, req: SceneSplitRequest, cancel_check: Callable[[], bool] | None = None) -> dict[str, Any]:
        started = time.perf_counter()
        is_cancelled = lambda: bool(cancel_check and cancel_check())  # noqa: E731
        records = []
        for vid in req.video_ids:
            rec = self.store.get(vid)
            if not rec or rec.get("kind") != "video":
                raise SceneSplitError(f"找不到视频素材：{vid}")
            records.append(rec)
        out_root = mode_day_dir(self.settings, "scene-split") / job_id
        inputs: list[SceneVideoResult] = []
        total_clips = 0
        report(3.0, "准备镜头检测", f"批量任务：{len(records)} 个视频 · ContentDetector 阈值 {req.threshold:g} · 最短 {req.min_scene_frames} 帧")
        for rec_index, rec in enumerate(records, start=1):
            if is_cancelled():
                raise TaskCancelled("任务已取消")
            source = Path(rec["path"])
            if not source.exists():
                raise SceneSplitError(f"视频文件不存在：{rec['filename']}")
            base_progress = 5.0 + 90.0 * (rec_index - 1) / len(records)
            report(base_progress + 1.0, "分析镜头切换", f"[{rec_index}/{len(records)}] {rec['filename']} · 正在扫描画面内容分数")
            scenes, meta = self._detect(source, req)
            if is_cancelled():
                raise TaskCancelled("任务已取消")
            stem = re.sub(r'[<>:"/\\|?*]+', "_", source.stem)[:60]
            video_dir = out_root / f"{rec_index:02d}_{stem}"
            video_dir.mkdir(parents=True, exist_ok=True)
            clips: list[SceneClipOut] = []
            for idx, (start, end, start_frame, end_frame) in enumerate(scenes, start=1):
                if is_cancelled():
                    raise TaskCancelled("任务已取消")
                duration = max(0.04, end - start)
                name = f"{stem}_scene_{idx:03d}.mp4"
                target = video_dir / name
                pct = base_progress + 2.0 + (88.0 / len(records)) * ((idx - 1) / max(1, len(scenes)))
                report(pct, "精确重编码切片", f"[{rec_index}/{len(records)}] 镜头 {idx}/{len(scenes)} · {start:.2f}s → {end:.2f}s · H.264/AAC")
                self._cut(source, target, start, duration, req.reencode)
                clips.append(SceneClipOut(
                    index=idx, filename=name, url=output_url(self.settings, target),
                    size=target.stat().st_size, start=round(start, 3), end=round(end, 3), duration=round(duration, 3),
                    start_frame=int(start_frame), end_frame=int(end_frame),
                ))
            total_clips += len(clips)
            inputs.append(SceneVideoResult(
                video_id=rec["id"], filename=rec["filename"], source_duration=round(meta["duration"], 3),
                width=meta.get("width"), height=meta.get("height"), fps=meta.get("fps"), scenes=clips,
            ))
            report(base_progress + 90.0 / len(records), "视频分割完成", f"{rec['filename']} → {len(clips)} 个镜头")
        elapsed = round(time.perf_counter() - started, 2)
        report(98.0, "校验分割结果", f"共 {len(inputs)} 个视频 · {total_clips} 个镜头文件")
        return SceneSplitResult(
            job_id=job_id, detector="PySceneDetect ContentDetector", threshold=req.threshold, min_scene_frames=req.min_scene_frames,
            min_scene_seconds=round(req.min_scene_frames / max(1e-6, inputs[0].fps or 30.0), 3), reencoded=req.reencode,
            inputs=inputs, total_clips=total_clips, elapsed_seconds=elapsed,
        ).model_dump()

    def _detect(self, source: Path, req: SceneSplitRequest) -> tuple[list[tuple[float, float, int, int]], dict[str, Any]]:
        from scenedetect import SceneManager, open_video
        from scenedetect.detectors import ContentDetector

        try:
            video = open_video(str(source))
            manager = SceneManager()
            detector = ContentDetector(threshold=req.threshold, min_scene_len=req.min_scene_frames)
            manager.add_detector(detector)
            manager.detect_scenes(video, show_progress=False)
            scene_list = manager.get_scene_list(start_in_scene=True)
        except Exception as exc:  # noqa: BLE001
            raise SceneSplitError(f"场景检测失败：{exc}") from exc
        meta = self._probe(source)
        fps = float(video.frame_rate or meta.get("fps") or 30.0)
        duration = float(video.duration.get_seconds() or meta.get("duration") or 0.0)
        if not scene_list:
            scene_list = [(video.base_timecode, video.duration)]
        scenes: list[tuple[float, float, int, int]] = []
        last_frame = int(round(duration * fps))
        for i, (start_tc, end_tc) in enumerate(scene_list):
            start = float(start_tc.get_seconds())
            end = float(end_tc.get_seconds())
            start_frame = int(start_tc.get_frames())
            end_frame = int(end_tc.get_frames())
            if i == len(scene_list) - 1 or end_frame <= 0:
                end = max(end, duration) if duration > 0 else end
                end_frame = max(end_frame, last_frame)
            end = min(end, duration) if duration > 0 else end
            if end - start > 0.03:
                scenes.append((start, end, start_frame, min(end_frame, last_frame) if last_frame else end_frame))
        meta.update({"fps": round(fps, 4), "duration": duration or meta.get("duration") or 0.0})
        return scenes, meta

    def _cut(self, source: Path, target: Path, start: float, duration: float, reencode: bool) -> None:
        ffmpeg = shutil.which(self.settings.ffmpeg_bin) or self.settings.ffmpeg_bin
        if reencode:
            args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-nostdin", "-ss", f"{start:.4f}", "-t", f"{duration:.4f}", "-i", str(source),
                    "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(target)]
        else:
            args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-nostdin", "-ss", f"{start:.4f}", "-t", f"{duration:.4f}", "-i", str(source),
                    "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", "-avoid_negative_ts", "make_zero", str(target)]
        proc = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=480, check=False)
        if proc.returncode != 0 or not target.exists() or target.stat().st_size < 1024:
            detail = proc.stderr.decode("utf-8", errors="replace").strip().splitlines()
            target.unlink(missing_ok=True)
            raise SceneSplitError("镜头切片编码失败：" + (detail[-1][:400] if detail else f"FFmpeg 退出码 {proc.returncode}"))

    def _probe(self, path: Path) -> dict[str, Any]:
        ffprobe = shutil.which(self.settings.ffprobe_bin) or self.settings.ffprobe_bin
        proc = subprocess.run([ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=False)
        if proc.returncode != 0:
            return {}
        try:
            raw = json.loads(proc.stdout.decode("utf-8", errors="replace"))
        except Exception:
            return {}
        info: dict[str, Any] = {"duration": float(raw.get("format", {}).get("duration") or 0.0)}
        for stream in raw.get("streams", []):
            if stream.get("codec_type") == "video":
                info.update({"width": stream.get("width"), "height": stream.get("height")})
                rate = str(stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "30/1")
                try:
                    a, b = rate.split("/")
                    info["fps"] = float(a) / float(b or 1)
                except Exception:
                    info["fps"] = 30.0
                break
        return info
