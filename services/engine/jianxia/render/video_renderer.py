from __future__ import annotations

import json
import logging
import math
import random
import re
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from ..assets import AssetStore
from ..audio.beat_analyzer import BeatAnalyzer
from ..core.config import Settings
from ..core.output_paths import mode_day_dir, output_relpath, output_url, resolve_output
from ..jobs.manager import TaskCancelled
from ..schemas.api import RenderRequest
from .light_fx import FX_DIRECTION_LABELS, FX_MODE_LABELS, PALETTE_LABELS, breath_period, gradient_colors, prepare_assets
from .timeline import plan_timeline

log = logging.getLogger("jianxia.render")
Progress = Callable[[float, str, str], None]

ASPECT_SIZES: dict[str, tuple[int, int]] = {
    "portrait": (1080, 1920),
    "landscape": (1920, 1080),
    "square": (1280, 1280),
}
LUT_MIX_CHOICES: tuple[str, ...] = ("none", "cinema", "warm", "neon", "forest", "ice", "blackgold", "sakura", "sunset", "midnight", "lime", "vintage", "mono")


class RenderError(RuntimeError):
    pass


class VideoRenderer:
    def __init__(self, settings: Settings, store: AssetStore, analyzer: BeatAnalyzer):
        self.settings = settings
        self.store = store
        self.analyzer = analyzer
        self._duration_cache: dict[str, float | None] = {}

    @staticmethod
    def _random_lut_assignments(seed: int, count: int) -> list[str]:
        """Seeded shuffled blocks guarantee a genuine mix of all 13 looks, not one random LUT."""
        rng = random.Random(int(seed) ^ 0x4C555453)
        result: list[str] = []
        while len(result) < count:
            block = list(LUT_MIX_CHOICES)
            rng.shuffle(block)
            result.extend(block)
        return result[:count]

    def _lut_fragment(self, name: str) -> str | None:
        if name == "none":
            return None
        if name == "random":
            raise RenderError("随机出片需要逐镜头分配 LUT，不能作为单一 LUT 使用")
        lut_path = self.settings.luts_dir / f"jx_{name}.cube"
        if not lut_path.exists():
            raise RenderError(f"找不到 LUT 预设：{name}")
        try:
            rel_lut = lut_path.relative_to(self.settings.project_root).as_posix()
        except ValueError:
            rel_lut = lut_path.resolve().as_posix().replace("\\", "/").replace(":", "\\:")
        return f"format=gbrp,lut3d=file={rel_lut}:interp=tetrahedral,format=yuv420p"

    @staticmethod
    def _motion_filter(local_i: int, frames: int, fps: int, width: int, height: int, motion: str, strength: float = 0.09, easing: str = "linear") -> str | None:
        """Per-slot Ken Burns motion on a normalised clip; header preserves every output frame."""
        if not motion or motion == "none":
            return None
        den = max(1, frames - 1)
        p = f"(0.5-0.5*cos(PI*on/{den}))" if easing == "ease_in_out" else f"(on/{den})"
        z = "1.0"
        if motion == "zoomin":
            z = f"1.0+{strength:.4f}*{p}"
        elif motion == "zoomout":
            z = f"1.0+{strength:.4f}-{strength:.4f}*{p}"
        elif motion == "quick_push":
            z = f"1.0+{max(strength, 0.17):.4f}*{p}"
        elif motion in {"panleft", "panright", "panup", "pandown"}:
            z = f"1.0+{max(strength, 0.04):.4f}"
        elif motion == "breath":
            z = f"1.03+{strength:.4f}+{strength:.4f}*sin(2*PI*on/{max(1, frames)}*2)"
        x = "(iw-iw/zoom)/2"
        y = "(ih-ih/zoom)/2"
        if motion == "panleft":
            x = f"(iw-iw/zoom)*{p}"
        elif motion == "panright":
            x = f"(iw-iw/zoom)*(1-{p})"
        elif motion == "panup":
            y = f"(ih-ih/zoom)*(1-{p})"
        elif motion == "pandown":
            y = f"(ih-ih/zoom)*{p}"
        return f"[v{local_i}]zoompan=z='{z}':x='{x}':y='{y}':d=1:s={width}x{height}:fps={fps},format=yuv420p[vm{local_i}]"

    def _lut_report(self, seed: int, count: int) -> dict[str, Any]:
        assignments = self._random_lut_assignments(seed, count)
        counts: dict[str, int] = {}
        for name in assignments:
            counts[name] = counts.get(name, 0) + 1
        return {"lut_assignments": assignments, "lut_counts": counts}

    def render(self, job_id: str, report: Progress, req: RenderRequest, cancel_check: Callable[[], bool] | None = None, direction: dict[str, Any] | None = None, output_mode: str | None = None) -> dict[str, Any]:
        """Render the edit, then optionally burn real dynamic light effects into the MP4."""
        total_started = time.perf_counter()
        mode = output_mode or ("template" if direction and direction.get("strategy") == "template" else "render")
        result = self._render_core(job_id, report, req, cancel_check, direction, mode)
        if req.fx_mode == "off" or req.fx_intensity <= 0:
            result["fx"] = {"mode": "off", "mode_label": FX_MODE_LABELS["off"], "intensity": req.fx_intensity, "direction": req.fx_direction}
            return result
        offer = result.get("render_seconds")
        try:
            metadata = self._apply_light_fx(job_id=job_id, report=report, is_cancelled=cancel_check or (lambda: False), req=req, result=result, work_dir=self.settings.jobs_dir / job_id / "work")
        except Exception:
            resolve_output(self.settings, result).unlink(missing_ok=True)
            raise
        if offer is not None:
            result["render_core_seconds"] = offer
        result["render_seconds"] = round(time.perf_counter() - total_started, 2)
        result["fx"] = metadata
        return result

    def _apply_light_fx(self, *, job_id: str, report: Progress, is_cancelled: Callable[[], bool], req: RenderRequest, result: dict[str, Any], work_dir: Path) -> dict[str, Any]:
        """Post-grade delivery pass: procedural RGBA light layers + subtle beat breathing, burned into H.264."""
        started = time.perf_counter()
        width, height, fps = int(result["width"]), int(result["height"]), int(result.get("fps") or req.fps)
        duration = float(result.get("audio_duration") or result["duration"])
        output_path = resolve_output(self.settings, result)
        fx_dir = work_dir / "fx_assets"
        fx_dir.mkdir(parents=True, exist_ok=True)
        period = breath_period(result.get("bpm"))
        assets = prepare_assets(work_dir=fx_dir, width=width, height=height, fps=fps, mode=req.fx_mode, intensity=req.fx_intensity, direction=req.fx_direction, lut=req.lut)
        assets["period"] = period
        ffmpeg = shutil.which(self.settings.ffmpeg_bin) or self.settings.ffmpeg_bin
        args: list[str] = [ffmpeg, "-hide_banner", "-y", "-nostdin", "-loglevel", "warning", "-progress", "pipe:1", "-nostats", "-i", str(output_path)]
        graph: list[str] = [f"[0:v]setpts=PTS-STARTPTS,fps={fps},format=yuv420p[fxbase]"]
        current = "fxbase"
        next_input = 1
        level = float(assets["level"])
        if assets["bloom"]:
            opacity = min(0.30, 0.115 * level)
            graph.append(f"[{current}]split=2[fxmain][fxsoft]")
            graph.append("[fxsoft]gblur=sigma=16:steps=2[fxglow]")
            graph.append(f"[fxmain][fxglow]blend=all_mode=screen:all_opacity={opacity:.4f}:shortest=1[fxbloom]")
            current = "fxbloom"
        if assets["ambient"]:
            idx = next_input
            args += ["-loop", "1", "-framerate", str(fps), "-i", str(assets["ambient"])]
            next_input += 1
            graph.append(f"[{idx}:v]format=rgba,setpts=PTS-STARTPTS[fxambient]")
            graph.append(f"[{current}][fxambient]overlay=0:0:format=auto:shortest=1[fxwithambient]")
            current = "fxwithambient"
        if assets["sweep"]:
            sweep = assets["sweep"]
            idx = next_input
            args += ["-stream_loop", "-1", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{sweep['width']}x{sweep['height']}", "-r", str(fps), "-i", str(sweep["path"])]
            next_input += 1
            graph.append(f"[{idx}:v]setpts=PTS-STARTPTS,scale={width}:{height}:flags=bicubic,format=rgba[fxrays]")
            graph.append(f"[{current}][fxrays]overlay=0:0:format=auto:shortest=1[fxwithsweep]")
            current = "fxwithsweep"
        if assets["ring_mask"]:
            mask_idx = next_input
            args += ["-loop", "1", "-framerate", str(fps), "-i", str(assets["ring_mask"])]
            next_input += 1
            c0, c1, c2 = gradient_colors(assets["palette"])
            speed = round(0.10 + 0.012 * level, 4)
            gradient_expr = f"gradients=s={width}x{height}:r={fps}:nb_colors=3:c0={c0}:c1={c1}:c2={c2}:type=linear:speed={speed}:d={duration:.4f}"
            args += ["-f", "lavfi", "-t", f"{duration:.4f}", "-i", gradient_expr]
            next_input += 1
            graph.append(f"[{mask_idx}:v]format=gray,setpts=PTS-STARTPTS[fxringmask]")
            graph.append(f"[{mask_idx + 1}:v]format=rgb24,setpts=PTS-STARTPTS[fxringrgb]")
            graph.append("[fxringrgb][fxringmask]alphamerge[fxring]")
            graph.append(f"[{current}][fxring]overlay=0:0:format=auto:shortest=1[fxwithring]")
            current = "fxwithring"
        amp = min(1.0, level)
        pulse = f"(0.5-0.5*cos(2*PI*t/{period:.4f}))"
        brightness = 0.017 * amp
        saturation = 0.036 * amp
        contrast = 0.016 * amp
        graph.append(
            f"[{current}]eq=eval=frame:brightness='{brightness:.5f}*{pulse}':saturation='1+{saturation:.5f}*{pulse}':contrast='1+{contrast:.5f}*{pulse}',format=yuv420p[fxvout]"
        )
        fc_path = work_dir / "fx_filter.txt"
        fc_path.write_text(";\n".join(graph), encoding="utf-8")
        temp_path = work_dir / "fx_final.mp4"
        temp_path.unlink(missing_ok=True)
        args += ["-filter_complex_script", str(fc_path), "-map", "[fxvout]", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", "-t", f"{duration:.4f}", "-max_muxing_queue_size", "1024", str(temp_path)]
        description = f"{FX_MODE_LABELS[req.fx_mode]} · 强度 {req.fx_intensity}% · {FX_DIRECTION_LABELS[req.fx_direction]} · 呼吸 {period:.2f}s"
        report(98.1, "烧录动态光效", description)
        self._run_capture(args, is_cancelled, lambda cur: report(98.1 + 1.6 * min(1.0, max(0.0, cur / max(duration, 0.01))), "烧录动态光效", description), "动态光效渲染失败", cwd=work_dir)
        if not temp_path.exists() or temp_path.stat().st_size < 2048:
            raise RenderError("FFmpeg 未生成有效的动态光效成片")
        temp_path.replace(output_path)
        result["size_bytes"] = output_path.stat().st_size
        # Raw sweep frames are temporary; the compact PNG assets can be useful for diagnostics.
        if assets["sweep"]:
            assets["sweep"]["path"].unlink(missing_ok=True)
        return {
            "mode": req.fx_mode, "mode_label": FX_MODE_LABELS[req.fx_mode], "intensity": req.fx_intensity,
            "direction": req.fx_direction, "direction_label": FX_DIRECTION_LABELS[req.fx_direction],
            "palette": PALETTE_LABELS.get(req.lut, PALETTE_LABELS["none"]), "bpm": result.get("bpm"),
            "period_seconds": round(period, 3), "breath": True, "bloom": bool(assets["bloom"]),
            "ambient": bool(assets["ambient"]), "sweep": bool(assets["sweep"]), "border": bool(assets["ring_mask"]),
            "fx_render_seconds": round(time.perf_counter() - started, 2), "burned_in": True,
        }

    def _render_core(self, job_id: str, report: Progress, req: RenderRequest, cancel_check: Callable[[], bool] | None = None, direction: dict[str, Any] | None = None, output_mode: str = "render") -> dict[str, Any]:
        started = time.perf_counter()
        def is_cancelled() -> bool:
            return bool(cancel_check and cancel_check())
        if is_cancelled():
            raise TaskCancelled("任务已取消")
        audio = self.store.get(req.audio_id)
        if not audio or audio.get("kind") != "audio":
            raise RenderError("找不到已上传的音频，请重新选择音乐")
        audio_path = Path(audio["path"])
        if not audio_path.exists():
            raise RenderError("音频源文件已不存在，请重新上传")

        media = self.store.many(req.media_ids)
        if req.mode == "mixed":
            # Mixed mode alternates every supplied image and video in the same timeline.
            media = [m for m in media if m.get("kind") in {"image", "video"}]
            kinds = {m.get("kind") for m in media}
            missing = [label for kind, label in (("image", "图片"), ("video", "视频")) if kind not in kinds]
            if missing:
                raise RenderError(f"混合卡点需要同时包含图片和视频素材：当前缺少{ '、'.join(missing) }，请先上传或选择缺少的素材")
        else:
            desired = "image" if req.mode == "image" else "video"
            media = [m for m in media if m.get("kind") == desired]
            if not media:
                need = "图片" if desired == "image" else "视频"
                raise RenderError(f"没有可用的{need}素材，请先在左侧选择或拖入{need}文件")

        report(4.0, "读取节拍分析", "正在加载音频节拍与命中时间表")
        analysis = self.analyzer.analyze(req.audio_id, audio_path, audio["filename"], req.detect_mode)
        if is_cancelled():
            raise TaskCancelled("任务已取消")
        beats = analysis["beats"]
        duration = float(analysis["duration"])
        seed = req.seed if req.seed is not None else int(time.time() * 1000) % 2_147_483_647
        is_pulse = req.rhythm_mode == "pulse" or direction is not None
        if direction is not None:
            plan = direction["plan"]
            order = direction["order"]
            strategy_text = str(plan.get("stage_label") or "自动编排")
        else:
            shot_budget = self.settings.max_pulse_shots if is_pulse else self.settings.max_render_cost
            plan = plan_timeline(
                beats,
                duration=duration,
                threshold=req.threshold,
                offset=req.beat_offset,
                transition=req.transition,
                transition_duration=req.transition_duration,
                fps=req.fps,
                seed=seed,
                max_clips=shot_budget,
                rhythm_mode=req.rhythm_mode,
                pulse_step=req.pulse_step,
                bpm=analysis.get("bpm"),
                pulse_transition_mode=req.pulse_transition_mode,
            )
            order = self._order_media(media, len(plan["boundaries"]), req.sort, seed)
            strategy_text = "持续鼓点脉冲" if is_pulse else "强度选拍"
        hard_cut = bool(plan.get("hard_cut"))
        if is_pulse and not hard_cut:
            applied = sum(1 for tr in plan["transitions"] if tr["duration"] > 0)
            transition_text = f"{applied} 个转场 / {len(plan['transitions'])} 个切点 · {plan.get('pulse_transition_mode')}"
        else:
            transition_text = "纯硬切" if hard_cut else f"{len(plan['transitions'])} 个拍点转场"
        report(8.0, "编排镜头节奏", f"{strategy_text} · 已规划 {len(plan['boundaries'])} 个镜头 · {transition_text}")

        width, height = ASPECT_SIZES[req.aspect]
        work_dir = self.settings.jobs_dir / job_id / "work"
        work_dir.mkdir(parents=True, exist_ok=True)
        out_dir = mode_day_dir(self.settings, output_mode)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_name = f"jx_{stamp}_{job_id[-6:]}.mp4"
        output_path = (out_dir / output_name).relative_to(self.settings.outputs_dir)
        fc_path = work_dir / "filter_complex.txt"

        if is_pulse and hard_cut:
            return self._render_hard_cut(
                job_id=job_id, report=report, is_cancelled=is_cancelled, req=req, plan=plan,
                order=order, audio_path=audio_path, width=width, height=height, duration=duration,
                work_dir=work_dir, output_path=output_path, started=started, analysis=analysis, beats=beats,
            )
        if is_pulse:
            return self._render_pulse_mixed(
                job_id=job_id, report=report, is_cancelled=is_cancelled, req=req, plan=plan,
                order=order, audio_path=audio_path, width=width, height=height, duration=duration,
                work_dir=work_dir, output_path=output_path, started=started, analysis=analysis, seed=seed,
            )

        final_path = self.settings.outputs_dir / output_path
        args = self._build_command(req, plan, order, audio_path, width, height, duration, final_path, fc_path, seed)
        log.info("FFmpeg render %s: %d clips, %dx%d@%d, mode=%s, lut=%s", job_id, len(order), width, height, req.fps, req.mode, req.lut)
        (work_dir / "ffmpeg_args.json").write_text(json.dumps({"args": args[:-1] + [final_path.name], "clips": order}, ensure_ascii=False, indent=2), encoding="utf-8")

        ffmpeg = shutil.which(self.settings.ffmpeg_bin) or self.settings.ffmpeg_bin
        try:
            proc = subprocess.Popen(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                cwd=str(self.settings.project_root),
            )
        except FileNotFoundError as exc:
            raise RenderError("未找到 FFmpeg，请确认 ffmpeg 已安装并在 PATH 中") from exc

        log_tail: list[str] = []
        last_reported = -1.0
        cancelled = False
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            if is_cancelled():
                cancelled = True
                proc.terminate()
                break
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    # Both keys have historically carried microseconds in FFmpeg's progress protocol.
                    current_sec = float(line.split("=", 1)[1]) / 1_000_000.0
                    pct = 8.0 + 86.0 * min(1.0, max(0.0, current_sec / max(duration, 0.01)))
                    if pct - last_reported >= 0.45:
                        last_reported = pct
                        effect = plan["transitions"][0]["effect"] if plan["transitions"] else "none"
                        report(pct, "合成画面与转场", f"FFmpeg · {len(order)} 段素材 · {req.fps} FPS · 输出 {width}×{height}")
                except (TypeError, ValueError):
                    pass
            elif line.startswith("out_time="):
                match = re.match(r"out_time=(\d+):(\d+):(\d+(?:\.\d+)?)", line)
                if match:
                    current_sec = int(match.group(1)) * 3600 + int(match.group(2)) * 60 + float(match.group(3))
                    pct = 8.0 + 86.0 * min(1.0, max(0.0, current_sec / max(duration, 0.01)))
                    if pct - last_reported >= 0.45:
                        last_reported = pct
                        report(pct, "合成画面与转场", f"FFmpeg · {len(order)} 段素材 · 输出 {width}×{height}")
            elif not line.startswith(("frame=", "fps=", "stream_0_", "bitrate=", "total_size=", "out_time_", "dup_frames=", "drop_frames=", "speed=", "progress=")):
                log_tail.append(line)
                if len(log_tail) > 40:
                    log_tail = log_tail[-40:]
        if cancelled:
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=4)
            final_path.unlink(missing_ok=True)
            shutil.rmtree(work_dir, ignore_errors=True)
            try:
                work_dir.parent.rmdir()
            except OSError:
                pass
            raise TaskCancelled("渲染已取消，FFmpeg 已停止并清理临时文件")
        return_code = proc.wait()
        if return_code != 0:
            tail = "\n".join(log_tail[-12:]) if log_tail else f"FFmpeg 退出码 {return_code}"
            final_path.unlink(missing_ok=True)
            raise RenderError("FFmpeg 渲染失败：" + tail[-1100:])
        if not final_path.exists() or final_path.stat().st_size < 2048:
            raise RenderError("FFmpeg 未生成有效的视频文件")

        report(96.0, "校验输出文件", "检查成片时长、编码与封装")
        probe = self._probe(final_path)
        elapsed = round(time.perf_counter() - started, 2)
        result: dict[str, Any] = {
            "job_id": job_id,
            "filename": output_name,
            "video_url": output_url(self.settings, out_dir / output_name), "output_relpath": output_path.as_posix(), "output_folder": out_dir.relative_to(self.settings.outputs_dir).as_posix(),
            "duration": round(float(probe.get("duration") or duration), 3),
            "audio_duration": duration,
            "width": int(probe.get("width") or width),
            "height": int(probe.get("height") or height),
            "fps": req.fps,
            "video_codec": probe.get("video_codec") or "h264",
            "audio_codec": probe.get("audio_codec") or "aac",
            "size_bytes": final_path.stat().st_size,
            "render_seconds": elapsed,
            "bpm": analysis.get("bpm"),
            "analysis_engine": analysis.get("engine"),
            "mode": req.mode,
            "media_kinds": sorted({m.get("kind") for m in order if m.get("kind")}),
            "aspect": req.aspect,
            "lut": req.lut,
            **(self._lut_report(seed, len(order)) if req.lut == "random" else {}),
            "transition_requested": req.transition,
            "cuts_requested": len(plan["cuts"]) if is_pulse else sum(1 for b in beats if float(b["strength"]) >= req.threshold),
            "cuts_used": len(plan["boundaries"]) - 1,
            "segments": len(plan["boundaries"]),
            "timeline": plan,
            "media_used": [m["filename"] for m in order],
            "limited": plan.get("limited", False),
            "seed": seed,
            "beat_preset": req.beat_preset,
            "rhythm_mode": req.rhythm_mode,
            "pulse_step": req.pulse_step if is_pulse else None,
            "render_strategy": "xfade" if len(order) > 1 else "single",
            "pulse_transition_mode": plan.get("pulse_transition_mode"),
        }
        return result

    def _render_hard_cut(
        self, *, job_id: str, report: Progress, is_cancelled: Callable[[], bool], req: RenderRequest,
        plan: dict[str, Any], order: list[dict[str, Any]], audio_path: Path, width: int, height: int,
        duration: float, work_dir: Path, output_path: str, started: float, analysis: dict[str, Any],
        beats: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Chunked hard-cut renderer for dense pulse edits.

        Each batch is a small independent filtergraph (images or videos, no xfade).
        Batches are encoded with identical parameters, concatenated by demuxer and
        muxed with the original audio. This removes the old 54-input single-graph
        limit while keeping memory bounded for hundreds of shots.
        """
        ffmpeg = shutil.which(self.settings.ffmpeg_bin) or self.settings.ffmpeg_bin
        shots = len(order)
        assert shots == len(plan["intervals"])
        fps = req.fps
        seed = int(plan.get("seed") or 0)
        rng = random.Random(seed ^ 0x5A17)
        chunks_dir = work_dir / "chunks"
        if chunks_dir.exists():
            shutil.rmtree(chunks_dir)
        chunks_dir.mkdir(parents=True, exist_ok=True)
        chunk_size = 18
        chunks = [list(range(i, min(i + chunk_size, shots))) for i in range(0, shots, chunk_size)]
        manifest: dict[str, Any] = {"strategy": "hard_cut_chunked", "shots": shots, "chunks": [], "luts": req.lut}
        random_luts = self._random_lut_assignments(seed, shots) if req.lut == "random" else []
        final_path = self.settings.outputs_dir / output_path
        try:
            for batch_index, indices in enumerate(chunks):
                args: list[str] = [ffmpeg, "-hide_banner", "-y", "-nostdin", "-loglevel", "warning", "-progress", "pipe:1", "-nostats"]
                filters: list[str] = []
                total_frames = 0
                shot_labels: list[str] = []
                for local_i, shot_i in enumerate(indices):
                    asset = order[shot_i]
                    path = Path(asset["path"])
                    if not path.exists():
                        raise RenderError(f"素材文件不存在：{asset['filename']}")
                    L = float(plan["intervals"][shot_i])
                    frames = max(1, int(round(L * fps)))
                    total_frames += frames
                    if asset["kind"] == "image":
                        args += ["-loop", "1", "-framerate", str(fps), "-t", f"{frames / fps:.6f}", "-i", str(path)]
                    else:
                        source_dur = self._probe(path).get("duration") or 0.0
                        start = float(asset["source_start"]) if asset.get("source_start") is not None else 0.0
                        if asset.get("source_start") is not None:
                            pass
                        elif source_dur > L + 0.12:
                            headroom = max(0.0, source_dur - L - 0.08)
                            start = rng.uniform(0.0, min(headroom, max(0.0, source_dur * 0.72)))
                        elif source_dur > 0.1:
                            start = rng.uniform(0.0, max(0.0, min(source_dur - 0.08, source_dur * 0.2)))
                        args += ["-stream_loop", "-1", "-ss", f"{start:.3f}", "-t", f"{L + 0.08:.4f}", "-i", str(path)]
                    filters.append(
                        f"[{local_i}:v:0]setpts=PTS-STARTPTS,fps={fps},scale={width}:{height}:force_original_aspect_ratio=increase:flags=bicubic,"
                        f"crop={width}:{height},setsar=1,format=yuv420p,trim=end_frame={frames},setpts=PTS-STARTPTS[v{local_i}]"
                    )
                    shot_label = f"v{local_i}"
                    motion = str(asset.get("motion") or "none")
                    if motion != "none":
                        mf = self._motion_filter(local_i, frames, fps, width, height, motion, float(asset.get("motion_strength", 0.09)), str(asset.get("motion_easing", "linear")))
                        if mf:
                            filters.append(mf)
                            shot_label = f"vm{local_i}"
                    if random_luts:
                        fragment = self._lut_fragment(random_luts[shot_i])
                        if fragment:
                            filters.append(f"[{shot_label}]{fragment}[vg{local_i}]")
                            shot_label = f"vg{local_i}"
                    shot_labels.append(shot_label)
                labels = "".join(f"[{label}]" for label in shot_labels)
                filters.append(f"{labels}concat=n={len(indices)}:v=1:a=0[vcat]")
                if req.lut not in {"none", "random"}:
                    fragment = self._lut_fragment(req.lut)
                    filters.append(f"[vcat]{fragment}[vout]")
                else:
                    filters.append("[vcat]format=yuv420p[vout]")
                fc = chunks_dir / f"chunk_{batch_index:03d}_filters.txt"
                fc.write_text(";\n".join(filters), encoding="utf-8")
                chunk_file = chunks_dir / f"chunk_{batch_index:03d}.mp4"
                args += [
                    "-filter_complex_script", str(fc), "-map", "[vout]", "-an", "-frames:v", str(total_frames),
                    "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(chunk_file),
                ]
                (chunks_dir / f"chunk_{batch_index:03d}_args.json").write_text(json.dumps(args, ensure_ascii=False), encoding="utf-8")
                chunk_duration = total_frames / fps

                def chunk_progress(cur: float, bi: int = batch_index, cd: float = chunk_duration) -> None:
                    fraction = (bi + min(1.0, max(0.0, cur / max(cd, 0.01)))) / len(chunks)
                    report(8.0 + 84.0 * fraction, plan.get("stage_label") or "极速硬切 · 分段合成", f"第 {bi + 1}/{len(chunks)} 批 · 共 {shots} 个镜头 · {fps} FPS · 输出 {width}×{height}")

                self._run_capture(args, is_cancelled, chunk_progress, f"第 {batch_index + 1} 批硬切渲染失败")
                if not chunk_file.exists() or chunk_file.stat().st_size < 2048:
                    raise RenderError(f"第 {batch_index + 1} 批未生成有效视频")
                manifest["chunks"].append({"file": f"chunks/{chunk_file.name}", "shots": [indices[0], indices[-1]], "frames": total_frames, "duration": round(chunk_duration, 4)})
            (work_dir / "hard_cut_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            concat_list = work_dir / "chunks.txt"
            concat_list.write_text("\n".join(f"file '{entry['file']}'" for entry in manifest["chunks"]) + "\n", encoding="utf-8")
            report(94.0, "封装音轨与成片", f"{len(chunks)} 批画面已合成 · 正在混入原始音频")
            mux_args = [
                ffmpeg, "-hide_banner", "-y", "-nostdin", "-loglevel", "warning", "-progress", "pipe:1", "-nostats",
                "-f", "concat", "-safe", "0", "-i", str(concat_list), "-i", str(audio_path),
                "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
                "-t", f"{duration:.4f}", "-movflags", "+faststart", "-shortest", "-max_muxing_queue_size", "1024", str(final_path),
            ]
            self._run_capture(mux_args, is_cancelled, lambda cur: report(94.0 + 3.4 * min(1.0, max(0.0, cur / max(duration, 0.01))), "封装音轨与成片", f"{shots} 个硬切镜头 · {fps} FPS · {width}×{height}"), "成片混流失败", cwd=work_dir)
            if not final_path.exists() or final_path.stat().st_size < 2048:
                raise RenderError("FFmpeg 未生成有效的视频文件")
            report(97.0, "校验输出文件", "检查成片时长、编码与封装")
            probe = self._probe(final_path)
            elapsed = round(time.perf_counter() - started, 2)
            shutil.rmtree(chunks_dir, ignore_errors=True)
            concat_list.unlink(missing_ok=True)
            return {
                "job_id": job_id, "filename": Path(output_path).name, "video_url": output_url(self.settings, final_path), "output_relpath": output_path.as_posix(), "output_folder": final_path.parent.relative_to(self.settings.outputs_dir).as_posix(),
                "duration": round(float(probe.get("duration") or duration), 3), "audio_duration": duration,
                "width": int(probe.get("width") or width), "height": int(probe.get("height") or height), "fps": fps,
                "video_codec": probe.get("video_codec") or "h264", "audio_codec": probe.get("audio_codec") or "aac",
                "size_bytes": final_path.stat().st_size, "render_seconds": elapsed, "bpm": analysis.get("bpm"),
                "analysis_engine": analysis.get("engine"), "mode": req.mode, "media_kinds": sorted({m.get("kind") for m in order if m.get("kind")}), "aspect": req.aspect, "lut": req.lut,
                **(self._lut_report(seed, len(order)) if req.lut == "random" else {}),
                "transition_requested": req.transition, "cuts_requested": len(plan["cuts"]), "cuts_used": len(plan["boundaries"]) - 1,
                "segments": len(plan["boundaries"]), "timeline": plan, "media_used": [m["filename"] for m in order],
                "limited": plan.get("limited", False), "seed": seed, "beat_preset": req.beat_preset, "rhythm_mode": req.rhythm_mode,
                "pulse_step": req.pulse_step, "render_strategy": "hard_cut_chunked", "hard_cut": True, "chunks_rendered": len(chunks),
                "pulse_transition_mode": plan.get("pulse_transition_mode"),
            }
        except TaskCancelled:
            final_path.unlink(missing_ok=True)
            shutil.rmtree(work_dir, ignore_errors=True)
            try:
                work_dir.parent.rmdir()
            except OSError:
                pass
            raise TaskCancelled("渲染已取消，分段 FFmpeg 已停止并清理临时文件")
        except Exception:
            final_path.unlink(missing_ok=True)
            raise

    def _render_pulse_mixed(
        self, *, job_id: str, report: Progress, is_cancelled: Callable[[], bool], req: RenderRequest,
        plan: dict[str, Any], order: list[dict[str, Any]], audio_path: Path, width: int, height: int,
        duration: float, work_dir: Path, output_path: str, started: float, analysis: dict[str, Any], seed: int,
    ) -> dict[str, Any]:
        """Chunked pulse renderer supporting arbitrary hard-cut / xfade mixtures.

        Each shot clip includes the outgoing transition overlap. Inside a batch, xfade
        joins boundary j when duration_j > 0, otherwise concat joins it with no overlap.
        Batch outputs are joined once more with the same rule (outer xfade offsets are
        global timeline boundaries). This keeps a 155-shot all-xfade pulse inside small
        18-shot filtergraphs instead of one giant graph.
        """
        ffmpeg = shutil.which(self.settings.ffmpeg_bin) or self.settings.ffmpeg_bin
        fps = req.fps
        shots = len(order)
        boundaries = [float(x) for x in plan["boundaries"]]
        transitions = plan["transitions"]
        rng = random.Random(seed ^ 0x5A17)
        chunks_dir = work_dir / "pulse_chunks"
        if chunks_dir.exists():
            shutil.rmtree(chunks_dir)
        chunks_dir.mkdir(parents=True, exist_ok=True)
        chunk_size = 18
        groups = [list(range(i, min(i + chunk_size, shots))) for i in range(0, shots, chunk_size)]
        manifest: dict[str, Any] = {
            "strategy": "pulse_mixed_chunked", "shots": shots, "chunks": [], "texture": plan.get("pulse_transition_mode"),
            "xfade_boundaries": [t["boundary_index"] for t in transitions if float(t["duration"]) > 0],
        }
        random_luts = self._random_lut_assignments(seed, shots) if req.lut == "random" else []
        final_path = self.settings.outputs_dir / output_path
        try:
            for gi, indices in enumerate(groups):
                first, last = indices[0], indices[-1]
                args: list[str] = [ffmpeg, "-hide_banner", "-y", "-nostdin", "-loglevel", "warning", "-progress", "pipe:1", "-nostats"]
                filters: list[str] = []
                shot_labels: list[str] = []
                for local_i, shot_i in enumerate(indices):
                    asset = order[shot_i]
                    path = Path(asset["path"])
                    if not path.exists():
                        raise RenderError(f"素材文件不存在：{asset['filename']}")
                    L = max(0.06, float(plan["clip_durations"][shot_i]))
                    if asset["kind"] == "image":
                        args += ["-loop", "1", "-framerate", str(fps), "-t", f"{L:.5f}", "-i", str(path)]
                    else:
                        source_dur = self._probe(path).get("duration") or 0.0
                        start = float(asset["source_start"]) if asset.get("source_start") is not None else 0.0
                        if asset.get("source_start") is not None:
                            pass
                        elif source_dur > L + 0.12:
                            headroom = max(0.0, source_dur - L - 0.08)
                            start = rng.uniform(0.0, min(headroom, max(0.0, source_dur * 0.72)))
                        elif source_dur > 0.1:
                            start = rng.uniform(0.0, max(0.0, min(source_dur - 0.08, source_dur * 0.2)))
                        args += ["-stream_loop", "-1", "-ss", f"{start:.3f}", "-t", f"{L + 0.06:.5f}", "-i", str(path)]
                    filters.append(
                        f"[{local_i}:v:0]setpts=PTS-STARTPTS,fps={fps},scale={width}:{height}:force_original_aspect_ratio=increase:flags=bicubic,"
                        f"crop={width}:{height},setsar=1,format=yuv420p,trim=duration={L:.5f},setpts=PTS-STARTPTS[v{local_i}]"
                    )
                    shot_label = f"v{local_i}"
                    motion = str(asset.get("motion") or "none")
                    if motion != "none":
                        mf = self._motion_filter(local_i, max(1, int(round(L * fps))), fps, width, height, motion, float(asset.get("motion_strength", 0.09)), str(asset.get("motion_easing", "linear")))
                        if mf:
                            filters.append(mf)
                            shot_label = f"vm{local_i}"
                    if random_luts:
                        fragment = self._lut_fragment(random_luts[shot_i])
                        if fragment:
                            filters.append(f"[{shot_label}]{fragment}[vg{local_i}]")
                            shot_label = f"vg{local_i}"
                    shot_labels.append(shot_label)
                current = shot_labels[0]
                for local_j in range(1, len(indices)):
                    shot_i = indices[local_j]
                    tr = transitions[shot_i - 1]
                    D = float(tr["duration"])
                    raw_label = f"vr{local_j}"
                    next_label = f"vm{local_j}"
                    if D > 0:
                        local_offset = boundaries[shot_i] - boundaries[first]
                        filters.append(f"[{current}][{shot_labels[local_j]}]xfade=transition={tr['effect']}:duration={D:.4f}:offset={local_offset:.4f}[{raw_label}]")
                    else:
                        filters.append(f"[{current}][{shot_labels[local_j]}]concat=n=2:v=1:a=0[{raw_label}]")
                    # xfade requires identical input timebases; concat emits 1/1000000.
                    filters.append(f"[{raw_label}]settb=1/{fps},setpts=PTS-STARTPTS[{next_label}]")
                    current = next_label
                filters.append(f"[{current}]format=yuv420p[chunkout]")
                fc = chunks_dir / f"chunk_{gi:03d}_filters.txt"
                fc.write_text(";\n".join(filters), encoding="utf-8")
                chunk_file = chunks_dir / f"chunk_{gi:03d}.mp4"
                args += [
                    "-filter_complex_script", str(fc), "-map", "[chunkout]", "-an", "-r", str(fps),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(chunk_file),
                ]
                (chunks_dir / f"chunk_{gi:03d}_args.json").write_text(json.dumps(args, ensure_ascii=False), encoding="utf-8")
                outgoing = float(transitions[last]["duration"]) if last < shots - 1 else 0.0
                group_end = boundaries[last + 1] if last < shots - 1 else float(plan["duration"])
                chunk_duration = group_end - boundaries[first] + outgoing

                def chunk_progress(cur: float, bi: int = gi, cd: float = chunk_duration) -> None:
                    fraction = (bi + min(1.0, max(0.0, cur / max(cd, 0.01)))) / len(groups)
                    report(8.0 + 80.0 * fraction, plan.get("stage_label") or "极速脉冲 · 分段混合转场", f"第 {bi + 1}/{len(groups)} 批 · {shots} 个镜头 · {plan.get('pulse_transition_mode')} · {fps} FPS")

                self._run_capture(args, is_cancelled, chunk_progress, f"第 {gi + 1} 批脉冲合成失败")
                if not chunk_file.exists() or chunk_file.stat().st_size < 2048:
                    raise RenderError(f"第 {gi + 1} 批未生成有效视频")
                manifest["chunks"].append({"file": chunk_file.name, "shots": [first, last], "duration": round(chunk_duration, 4), "actual_duration": round(float(self._probe(chunk_file).get("duration") or 0.0), 4)})
            (work_dir / "pulse_mixed_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

            # Outer assembly: small graph over batch files, then re-encode once with audio.
            report(89.0, "合成转场与音轨", f"{len(groups)} 批画面 · {len(manifest['xfade_boundaries'])} 个转场 · 正在封装")
            outer: list[str] = [ffmpeg, "-hide_banner", "-y", "-nostdin", "-loglevel", "warning", "-progress", "pipe:1", "-nostats"]
            for entry in manifest["chunks"]:
                outer += ["-i", str(chunks_dir / entry["file"])]
            outer += ["-i", str(audio_path)]
            ofilters: list[str] = [f"[{gi}:v:0]fps={fps},settb=1/{fps},setpts=PTS-STARTPTS[g{gi}]" for gi in range(len(groups))]
            current = "g0"
            for gi in range(1, len(groups)):
                first_shot = groups[gi][0]
                tr = transitions[first_shot - 1]
                D = float(tr["duration"])
                raw_label = f"gor{gi}"
                next_label = f"go{gi}"
                if D > 0:
                    ofilters.append(f"[{current}][g{gi}]xfade=transition={tr['effect']}:duration={D:.4f}:offset={float(tr['at']):.4f}[{raw_label}]")
                else:
                    ofilters.append(f"[{current}][g{gi}]concat=n=2:v=1:a=0[{raw_label}]")
                ofilters.append(f"[{raw_label}]settb=1/{fps},setpts=PTS-STARTPTS[{next_label}]")
                current = next_label
            if req.lut not in {"none", "random"}:
                fragment = self._lut_fragment(req.lut)
                ofilters.append(f"[{current}]{fragment}[vout]")
            else:
                ofilters.append(f"[{current}]format=yuv420p[vout]")
            outer_fc = work_dir / "pulse_outer_filters.txt"
            outer_fc.write_text(";\n".join(ofilters), encoding="utf-8")
            outer += [
                "-filter_complex_script", str(outer_fc), "-map", "[vout]", "-map", f"{len(groups)}:a:0",
                "-t", f"{duration:.4f}", "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2", "-movflags", "+faststart", "-shortest",
                "-max_muxing_queue_size", "1024", str(final_path),
            ]
            self._run_capture(outer, is_cancelled, lambda cur: report(89.0 + 8.0 * min(1.0, max(0.0, cur / max(duration, 0.01))), "合成转场与音轨", f"{shots} 个镜头 · {len(manifest['xfade_boundaries'])} 个转场 · {fps} FPS"), "最终脉冲成片合成失败")
            if not final_path.exists() or final_path.stat().st_size < 2048:
                raise RenderError("FFmpeg 未生成有效的视频文件")
            report(98.0, "校验输出文件", "检查成片时长、编码与封装")
            probe = self._probe(final_path)
            elapsed = round(time.perf_counter() - started, 2)
            shutil.rmtree(chunks_dir, ignore_errors=True)
            return {
                "job_id": job_id, "filename": Path(output_path).name, "video_url": output_url(self.settings, final_path), "output_relpath": output_path.as_posix(), "output_folder": final_path.parent.relative_to(self.settings.outputs_dir).as_posix(),
                "duration": round(float(probe.get("duration") or duration), 3), "audio_duration": duration,
                "width": int(probe.get("width") or width), "height": int(probe.get("height") or height), "fps": fps,
                "video_codec": probe.get("video_codec") or "h264", "audio_codec": probe.get("audio_codec") or "aac",
                "size_bytes": final_path.stat().st_size, "render_seconds": elapsed, "bpm": analysis.get("bpm"),
                "analysis_engine": analysis.get("engine"), "mode": req.mode, "media_kinds": sorted({m.get("kind") for m in order if m.get("kind")}), "aspect": req.aspect, "lut": req.lut,
                **(self._lut_report(seed, len(order)) if req.lut == "random" else {}),
                "transition_requested": req.transition, "cuts_requested": len(plan["cuts"]), "cuts_used": len(plan["boundaries"]) - 1,
                "segments": len(plan["boundaries"]), "timeline": plan, "media_used": [m["filename"] for m in order],
                "limited": plan.get("limited", False), "seed": seed, "beat_preset": req.beat_preset, "rhythm_mode": req.rhythm_mode,
                "pulse_step": req.pulse_step, "pulse_transition_mode": plan.get("pulse_transition_mode"),
                "render_strategy": "pulse_mixed_chunked", "hard_cut": False, "chunks_rendered": len(groups),
                "xfade_count": len(manifest["xfade_boundaries"]),
            }
        except TaskCancelled:
            final_path.unlink(missing_ok=True)
            shutil.rmtree(work_dir, ignore_errors=True)
            try:
                work_dir.parent.rmdir()
            except OSError:
                pass
            raise TaskCancelled("渲染已取消，分段 FFmpeg 已停止并清理临时文件")
        except Exception:
            final_path.unlink(missing_ok=True)
            raise

    def _run_capture(self, args: list[str], is_cancelled: Callable[[], bool], on_time: Callable[[float], None], label: str, cwd: Path | None = None) -> None:
        """Run one FFmpeg stage with live progress and cooperative cancellation."""
        try:
            proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1, cwd=str(cwd or self.settings.project_root))
        except FileNotFoundError as exc:
            raise RenderError("未找到 FFmpeg，请确认 ffmpeg 已安装并在 PATH 中") from exc
        tail: list[str] = []
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            if is_cancelled():
                proc.terminate()
                try:
                    proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=4)
                raise TaskCancelled("渲染已取消")
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    on_time(float(line.split("=", 1)[1]) / 1_000_000.0)
                except (TypeError, ValueError):
                    pass
            elif line.startswith("out_time="):
                match = re.match(r"out_time=(\d+):(\d+):(\d+(?:\.\d+)?)", line)
                if match:
                    on_time(int(match.group(1)) * 3600 + int(match.group(2)) * 60 + float(match.group(3)))
            elif not line.startswith(("frame=", "fps=", "stream_0_", "bitrate=", "total_size=", "out_time_", "dup_frames=", "drop_frames=", "speed=", "progress=")):
                tail.append(line)
                if len(tail) > 40:
                    tail = tail[-40:]
        return_code = proc.wait()
        if return_code != 0:
            detail = "\n".join(tail[-12:]) if tail else f"FFmpeg 退出码 {return_code}"
            raise RenderError(label + "：" + detail[-1100:])

    def _order_media(self, media: list[dict[str, Any]], needed: int, sort: str, seed: int) -> list[dict[str, Any]]:
        rng = random.Random(seed)
        pool = sorted(media, key=lambda m: self._natural_key(m["filename"])) if sort == "name" else list(media)
        if sort == "random":
            rng.shuffle(pool)
        order: list[dict[str, Any]] = []
        while len(order) < needed:
            round_items = list(pool)
            if sort == "random":
                rng.shuffle(round_items)
            if order and len(round_items) > 1 and round_items[0]["id"] == order[-1]["id"]:
                round_items[0], round_items[1] = round_items[1], round_items[0]
            order.extend(round_items)
        return order[:needed]

    @staticmethod
    def _natural_key(text: str) -> list[Any]:
        return [int(token) if token.isdigit() else token.lower() for token in re.split(r"(\d+)", text)]

    def _build_command(
        self, req: RenderRequest, plan: dict[str, Any], order: list[dict[str, Any]],
        audio_path: Path, width: int, height: int, duration: float,
        output_path: Path, fc_path: Path, seed: int,
    ) -> list[str]:
        ffmpeg = shutil.which(self.settings.ffmpeg_bin) or self.settings.ffmpeg_bin
        rng = random.Random(seed ^ 0x5A17)
        args: list[str] = [ffmpeg, "-hide_banner", "-y", "-nostdin", "-loglevel", "warning", "-progress", "pipe:1", "-nostats"]
        filters: list[str] = []
        clips: list[dict[str, Any]] = []
        random_luts = self._random_lut_assignments(seed, len(order)) if req.lut == "random" else []
        shot_labels: list[str] = []
        for i, (asset, clip_duration) in enumerate(zip(order, plan["clip_durations"])):
            path = Path(asset["path"])
            if not path.exists():
                raise RenderError(f"素材文件不存在：{asset['filename']}")
            L = max(0.06, float(clip_duration))
            if asset["kind"] == "image":
                args += ["-loop", "1", "-framerate", str(req.fps), "-t", f"{L:.4f}", "-i", str(path)]
                clips.append({"index": i, "filename": asset["filename"], "kind": "image", "duration": L, "start": 0.0})
            else:
                source_dur = self._probe(path).get("duration") or 0.0
                start = float(asset["source_start"]) if asset.get("source_start") is not None else 0.0
                if asset.get("source_start") is not None:
                    pass
                elif source_dur > L + 0.12:
                    headroom = max(0.0, source_dur - L - 0.08)
                    # Spread starts across the source while keeping a deterministic seeded choice.
                    start = rng.uniform(0.0, min(headroom, max(0.0, source_dur * 0.72)))
                elif source_dur > 0.1:
                    start = rng.uniform(0.0, max(0.0, min(source_dur - 0.08, source_dur * 0.2)))
                args += ["-stream_loop", "-1", "-ss", f"{start:.3f}", "-t", f"{L:.4f}", "-i", str(path)]
                clips.append({"index": i, "filename": asset["filename"], "kind": "video", "duration": L, "start": round(start, 3)})
            filters.append(
                f"[{i}:v:0]setpts=PTS-STARTPTS,fps={req.fps},scale={width}:{height}:force_original_aspect_ratio=increase:flags=bicubic,"
                f"crop={width}:{height},setsar=1,format=yuv420p,trim=duration={L:.4f},setpts=PTS-STARTPTS[v{i}]"
            )
            shot_label = f"v{i}"
            if random_luts:
                fragment = self._lut_fragment(random_luts[i])
                if fragment:
                    filters.append(f"[{shot_label}]{fragment}[vg{i}]")
                    shot_label = f"vg{i}"
            shot_labels.append(shot_label)

        count = len(order)
        if count == 1:
            chain_out = shot_labels[0]
        else:
            current = shot_labels[0]
            for j, tr in enumerate(plan["transitions"], start=1):
                next_label = "vfinalraw" if j == count - 1 else f"vx{j}"
                filters.append(
                    f"[{current}][{shot_labels[j]}]xfade=transition={tr['effect']}:duration={float(tr['duration']):.4f}:offset={float(tr['at']):.4f}[{next_label}]"
                )
                current = next_label
            chain_out = current
        if req.lut not in {"none", "random"}:
            fragment = self._lut_fragment(req.lut)
            filters.append(f"[{chain_out}]{fragment}[vout]")
        else:
            filters.append(f"[{chain_out}]format=yuv420p[vout]")
        fc_path.write_text(";\n".join(filters), encoding="utf-8")
        audio_index = count
        args += ["-i", str(audio_path), "-filter_complex_script", str(fc_path), "-map", "[vout]", "-map", f"{audio_index}:a:0"]
        args += [
            "-t", f"{duration:.4f}", "-r", str(req.fps),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            "-movflags", "+faststart", "-shortest", "-max_muxing_queue_size", "1024",
            str(output_path),
        ]
        return args

    def _probe(self, path: Path) -> dict[str, Any]:
        key = str(path)
        if key in self._duration_cache and path.suffix.lower() not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}:
            return {"duration": self._duration_cache[key]}
        ffprobe = shutil.which(self.settings.ffprobe_bin) or self.settings.ffprobe_bin
        cmd = [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)]
        try:
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=False)
        except Exception:
            return {}
        if proc.returncode != 0:
            return {}
        try:
            raw = json.loads(proc.stdout.decode("utf-8", errors="replace"))
        except Exception:
            return {}
        info: dict[str, Any] = {}
        try:
            info["duration"] = float(raw.get("format", {}).get("duration") or 0.0)
        except (TypeError, ValueError):
            info["duration"] = 0.0
        for stream in raw.get("streams", []):
            if stream.get("codec_type") == "video" and "width" not in info:
                info["width"] = stream.get("width")
                info["height"] = stream.get("height")
                info["video_codec"] = stream.get("codec_name")
            elif stream.get("codec_type") == "audio" and "audio_codec" not in info:
                info["audio_codec"] = stream.get("codec_name")
        self._duration_cache[key] = info.get("duration")
        return info
