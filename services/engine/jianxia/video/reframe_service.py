"""Reframe Studio: canvas conversion, background filling, synchronized triptych and manual region crop."""
from __future__ import annotations

import json
import logging
import math
import os
import shutil
import subprocess
import time
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable

import cv2
import numpy as np

from ..assets import AssetStore
from ..core.config import Settings
from ..core.output_paths import mode_day_dir, output_url
from ..jobs.manager import TaskCancelled

log = logging.getLogger("jianxia.reframe")
Progress = Callable[[float, str, str], None]
LAYOUT_LABELS = {"pad_black": "纯黑留边", "blur": "模糊背景", "triptych": "三联同步重复", "crop_fill": "裁切填满", "split_screen": "三片分屏"}


def _ascii_opencv_cache() -> Path:
    """OpenCV on Windows cannot open cascade XML from a Unicode path, including this user's Temp."""
    roots = [Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Temp", Path(r"C:\ProgramData") / "JianxiaAI"]
    for root in roots:
        if not str(root).isascii():
            continue
        target = root / "jianxia-opencv"
        try:
            target.mkdir(parents=True, exist_ok=True)
            probe = target / "write.ok"
            probe.write_bytes(b"1")
            probe.unlink(missing_ok=True)
            return target
        except OSError:
            continue
    raise ReframeError("无法准备人脸检测模型缓存目录")


def _load_cascade(xml_path: Path) -> cv2.CascadeClassifier:
    classifier = cv2.CascadeClassifier(str(xml_path))
    if not classifier.empty():
        return classifier
    if not xml_path.is_file():
        raise ReframeError(f"找不到人脸检测模型：{xml_path.name}")
    copied = _ascii_opencv_cache() / xml_path.name
    if not copied.is_file() or copied.stat().st_size != xml_path.stat().st_size:
        copied.write_bytes(xml_path.read_bytes())
    classifier = cv2.CascadeClassifier(str(copied))
    if classifier.empty():
        raise ReframeError(f"无法加载人脸检测模型：{xml_path.name}")
    return classifier


class ReframeError(RuntimeError):
    pass


class ReframeService:
    def __init__(self, settings: Settings, store: AssetStore):
        self.settings = settings
        self.store = store

    def _probe(self, path: Path) -> dict[str, Any]:
        ffprobe = shutil.which(self.settings.ffprobe_bin) or self.settings.ffprobe_bin
        try:
            raw = json.loads(subprocess.run([ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=False).stdout.decode("utf-8", errors="replace"))
        except Exception as exc:  # noqa: BLE001
            raise ReframeError("无法读取视频元数据：" + str(exc)) from exc
        video = next((s for s in raw.get("streams", []) if s.get("codec_type") == "video"), None)
        if not video:
            raise ReframeError("所选素材没有可用视频画面")
        audio = next((s for s in raw.get("streams", []) if s.get("codec_type") == "audio"), None)
        width, height = int(video.get("width") or 0), int(video.get("height") or 0)
        rotation = 0
        try:
            rotation = int(float((video.get("tags") or {}).get("rotate", 0)))
        except (TypeError, ValueError):
            rotation = 0
        for side in video.get("side_data_list") or []:
            if "rotation" in side:
                try:
                    rotation = int(float(side["rotation"]))
                except (TypeError, ValueError):
                    pass
        if abs(rotation) % 180 == 90:
            width, height = height, width
        rate_text = str(video.get("avg_frame_rate") or video.get("r_frame_rate") or "30/1")
        try:
            rate = Fraction(rate_text)
            fps = float(rate) if rate > 0 else 30.0
        except (ValueError, ZeroDivisionError):
            rate, fps = Fraction(30, 1), 30.0
        duration = float(raw.get("format", {}).get("duration") or video.get("duration") or 0.0)
        if width < 2 or height < 2 or duration <= 0:
            raise ReframeError("视频尺寸或时长无效，无法重构画幅")
        return {
            "width": width, "height": height, "duration": round(duration, 4), "fps": round(fps, 4),
            "fps_rate": f"{rate.numerator}/{rate.denominator}", "rotation": rotation,
            "video_codec": video.get("codec_name"), "audio_codec": (audio or {}).get("codec_name"),
            "has_audio": audio is not None, "size_bytes": path.stat().st_size,
        }

    def metadata(self, video_id: str) -> dict[str, Any]:
        record = self.store.get(video_id)
        if not record or record.get("kind") != "video":
            raise ReframeError("找不到视频素材，请先上传或选择视频")
        path = Path(record["path"])
        if not path.exists():
            raise ReframeError("源视频文件已不存在，请重新上传")
        return {"video_id": video_id, "filename": record["filename"], **self._probe(path)}

    @staticmethod
    def _even(value: int) -> int:
        return max(2, int(value) // 2 * 2)

    def _crop_box(self, req: Any, sw: int, sh: int, tw: int, th: int) -> dict[str, int]:
        target_aspect, source_aspect = tw / th, sw / sh
        if req.crop_width is not None and req.crop_height is not None and req.crop_x is not None and req.crop_y is not None:
            cw = self._even(int(round(req.crop_width * sw)))
            ch = self._even(int(round(req.crop_height * sh)))
            x = max(0, min(sw - cw, int(round(req.crop_x * sw))))
            y = max(0, min(sh - ch, int(round(req.crop_y * sh))))
            if abs((cw / ch) / target_aspect - 1.0) > 0.035:
                raise ReframeError("裁剪框比例与目标画幅不一致，请重新框选")
        elif source_aspect > target_aspect:
            ch, cw = self._even(sh), self._even(int(round(sh * target_aspect)))
            x, y = max(0, (sw - cw) // 2), 0
        else:
            cw, ch = self._even(sw), self._even(int(round(sw / target_aspect)))
            x, y = 0, max(0, (sh - ch) // 2)
        return {"x": x, "y": y, "width": cw, "height": ch}

    @staticmethod
    def _overlay_filters() -> str:
        return "overlay=(W-w)/2:(H-h)/2:format=auto:shortest=1"

    @staticmethod
    def _piecewise(points: list[tuple[float, float]]) -> str:
        """Compact FFmpeg timeline expression for linear interpolation between keyframes."""
        expr = f"{points[-1][1]:.3f}"
        for index in range(len(points) - 2, -1, -1):
            t0, a = points[index]
            t1, b = points[index + 1]
            span = max(t1 - t0, 1e-6)
            segment = f"{a:.3f}+({b - a:.3f})*(t-{t0:.6f})/{span:.6f}"
            expr = f"if(lt(t,{t1:.6f}),{segment},{expr})"
        return expr

    def _auto_tracking_path(self, source: Path, meta: dict[str, Any], target_aspect: float) -> list[dict[str, float]]:
        """Subject tracking: Haar face first, HOG person fallback, then smoothed centre path."""
        sw, sh, duration = int(meta["width"]), int(meta["height"]), float(meta["duration"])
        if sw / sh > target_aspect:
            ch = float(sh)
            cw = ch * target_aspect
        else:
            cw = float(sw)
            ch = cw / target_aspect
        frontal_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
        profile_path = Path(cv2.data.haarcascades) / "haarcascade_profileface.xml"
        frontal = _load_cascade(frontal_path)
        profile = _load_cascade(profile_path)
        hog = cv2.HOGDescriptor()
        hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
        cap = cv2.VideoCapture(str(source))
        step = 0.5 if duration <= 30 else 0.75
        times = [round(min(duration - 0.02, i * step), 3) for i in range(max(2, int(math.ceil(duration / step))))]
        prev = None
        prev_gray = None
        track: list[dict[str, float]] = []
        for index, t in enumerate(times):
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            scale = 480.0 / max(1, frame.shape[1])
            small = cv2.resize(frame, (int(frame.shape[1] * scale), int(frame.shape[0] * scale)))
            gray = cv2.equalizeHist(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
            center = None
            faces = frontal.detectMultiScale(gray, 1.12, 4, minSize=(28, 28))
            if len(faces) == 0:
                faces = profile.detectMultiScale(gray, 1.12, 4, minSize=(28, 28))
            if len(faces):
                best = max(faces, key=lambda r: r[2] * r[3])
                center = (float(best[0] + best[2] / 2), float(best[1] + best[3] / 2))
            if center is None:
                try:
                    rects, _weights = hog.detectMultiScale(gray, winStride=(8, 8), padding=(8, 8), scale=1.08)
                    if len(rects):
                        r = max(rects, key=lambda b: b[2] * b[3])
                        center = (float(r[0] + r[2] / 2), float(r[1] + r[3] * 0.32))
                except cv2.error:
                    center = None
            if center is None and prev_gray is not None:
                diff = cv2.absdiff(gray, prev_gray)
                diff = cv2.GaussianBlur(diff, (0, 0), 11)
                _min, mx, _loc, loc = cv2.minMaxLoc(diff)
                if mx > 6:
                    center = (float(loc[0]), float(loc[1]))
            prev_gray = gray
            width_norm, height_norm = cw / sw, ch / sh
            if center is None:
                target = prev if prev is not None else (0.5, 0.45)
            else:
                target = (center[0] / small.shape[1], center[1] / small.shape[0])
            # Exponential smoothing suppresses detector jitter; first sample anchors at centre.
            smooth = target if prev is None else (prev[0] * 0.62 + target[0] * 0.38, prev[1] * 0.62 + target[1] * 0.38)
            prev = smooth
            x = max(0.0, min(1.0 - width_norm, smooth[0] - width_norm / 2))
            y = max(0.0, min(1.0 - height_norm, smooth[1] - height_norm / 2))
            track.append({"t": t, "x": round(x, 6), "y": round(y, 6), "width": round(width_norm, 6), "height": round(height_norm, 6), "source": "auto"})
        cap.release()
        if not track:
            track = [{"t": 0.0, "x": 0.5 - cw / sw / 2, "y": 0.5 - ch / sh / 2, "width": cw / sw, "height": ch / sh, "source": "auto"}]
        return track

    def _split_filters(self, records: list[tuple[dict[str, Any], Path, dict[str, Any]]], req: Any, tw: int, th: int) -> tuple[list[str], dict[str, Any]]:
        duration = min(float(m["duration"]) for _, _, m in records)
        fps = float(records[0][2]["fps"])
        gap = max(0, min(int(req.triptych_gap), min(tw, th) // 10))
        columns = tw / th >= 1.0
        if columns:
            base = max(2, (tw - 2 * gap) // 3)
            widths = [base, base, max(2, tw - 2 * (base + gap))]
            heights = [th, th, th]
            positions = [[0, 0], [base + gap, 0], [2 * (base + gap), 0]]
        else:
            base = max(2, (th - 2 * gap) // 3)
            heights = [base, base, max(2, th - 2 * (base + gap))]
            widths = [tw, tw, tw]
            positions = [[0, 0], [0, base + gap], [0, 2 * (base + gap)]]
        color = "0x" + req.background_color.lstrip("#")
        graph = [f"color=c={color}:s={tw}x{th}:r={fps:.6f}:d={duration:.6f}[spcanvas]"]
        for i, (cw, ch) in enumerate(zip(widths, heights)):
            graph.append(f"[{i}:v]fps={fps:.6f},scale={cw}:{ch}:force_original_aspect_ratio=increase:flags=lanczos,crop={cw}:{ch},setsar=1,format=yuv444p[sp{i}]")
        current = "spcanvas"
        for i, (x, y) in enumerate(positions):
            nxt = f"spo{i+1}"
            graph.append(f"[{current}][sp{i}]overlay={x}:{y}:format=auto:shortest=1[{nxt}]")
            current = nxt
        graph.append(f"[{current}]format=yuv420p[vout]")
        info = {"split_axis": "columns" if columns else "rows", "split_videos": [r["filename"] for r, _, _ in records], "split_duration": duration, "positions": positions, "cell_widths": widths, "cell_heights": heights, "gap": gap}
        return graph, info

    def _build_filters(self, req: Any, meta: dict[str, Any], tw: int, th: int) -> tuple[list[str], dict[str, Any]]:
        sw, sh = int(meta["width"]), int(meta["height"])
        color = "0x" + req.background_color.lstrip("#")
        duration, fps = float(meta["duration"]), float(meta["fps"])
        info: dict[str, Any] = {}
        if req.layout == "pad_black":
            return [f"[0:v]scale={tw}:{th}:force_original_aspect_ratio=decrease:flags=lanczos,pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2:color={color},setsar=1,format=yuv420p[vout]"], info
        if req.layout == "blur":
            bg_dim = -req.background_dim / 100.0
            bg_sat = req.background_saturation / 100.0
            graph = [
                "[0:v]split=2[fxfg][fxbg]",
                f"[fxbg]scale={tw}:{th}:force_original_aspect_ratio=increase:flags=bicubic,crop={tw}:{th}:(iw-{tw})/2:(ih-{th})/2,gblur=sigma={req.blur_sigma}:steps=2,eq=brightness={bg_dim:.3f}:saturation={bg_sat:.3f}[fxbgb]",
                f"[fxfg]scale={tw}:{th}:force_original_aspect_ratio=decrease:flags=lanczos[fxfgf]",
                f"[fxbgb][fxfgf]{self._overlay_filters()},setsar=1,format=yuv420p[vout]",
            ]
            return graph, info
        if req.layout == "crop_fill":
            keyframes: list[Any] = []
            if req.tracking_mode == "auto":
                keyframes = self._auto_tracking_path(Path(meta["_source_path"]), meta, tw / th)
            elif req.tracking_mode == "keyframes" and req.crop_keyframes:
                keyframes = sorted(req.crop_keyframes, key=lambda k: k.t)
            if len(keyframes) >= 2:
                duration_src = float(meta["duration"])
                samples = [({"t": float(k["t"]), "x": float(k["x"]), "y": float(k["y"]), "width": float(k["width"]), "height": float(k["height"])} if isinstance(k, dict) else {"t": float(k.t), "x": float(k.x), "y": float(k.y), "width": float(k.width), "height": float(k.height)}) for k in keyframes]
                first = samples[0]
                cw = self._even(int(round(float(first["width"]) * sw)))
                ch = self._even(int(round(float(first["height"]) * sh)))
                duration_src = max(duration_src, float(samples[-1]["t"]) + 0.001)
                if samples[0]["t"] > 0:
                    samples.insert(0, {**samples[0], "t": 0.0})
                if samples[-1]["t"] < duration_src:
                    samples.append({**samples[-1], "t": duration_src})
                xp: list[tuple[float, float]] = []
                yp: list[tuple[float, float]] = []
                for s in samples:
                    cx = (s["x"] + s["width"] / 2) * sw
                    cy = (s["y"] + s["height"] / 2) * sh
                    xp.append((s["t"], max(0.0, min(sw - cw, cx - cw / 2))))
                    yp.append((s["t"], max(0.0, min(sh - ch, cy - ch / 2))))
                xe, ye = self._piecewise(xp), self._piecewise(yp)
                info.update({"tracking_mode": req.tracking_mode, "tracking_samples": len(samples), "tracking_path": samples, "crop_pixels": {"width": cw, "height": ch}, "crop_size_locked_to_first": True})
                return [f"[0:v]crop={cw}:{ch}:x='{xe}':y='{ye}':exact=1,scale={tw}:{th}:flags=lanczos,setsar=1,format=yuv420p[vout]"], info
            box = self._crop_box(req, sw, sh, tw, th)
            info["crop_pixels"] = box
            info["crop_normalized"] = {k: round(box[k] / (sw if k in {"x", "width"} else sh), 6) for k in ("x", "y", "width", "height")}
            return [f"[0:v]crop={box['width']}:{box['height']}:{box['x']}:{box['y']}:exact=1,scale={tw}:{th}:flags=lanczos,setsar=1,format=yuv420p[vout]"], info
        # Triptych: three synchronized "cover" cells fill the entire canvas.
        # gap=0 is truly seamless edge-to-edge. Each cell can trim a little source edge
        # to fill its cell without stretching; the original audio is never repeated.
        src_aspect, target_aspect = sw / sh, tw / th
        axis = "columns" if target_aspect > src_aspect else "rows"
        gap = max(0, min(int(req.triptych_gap), min(tw, th) // 10))
        if axis == "columns":
            base_w = max(2, (tw - 2 * gap) // 3)
            widths = [base_w, base_w, max(2, tw - 2 * (base_w + gap))]
            heights = [th, th, th]
            xs = [0, base_w + gap, 2 * (base_w + gap)]
            ys = [0, 0, 0]
        else:
            base_h = max(2, (th - 2 * gap) // 3)
            heights = [base_h, base_h, max(2, th - 2 * (base_h + gap))]
            widths = [tw, tw, tw]
            ys = [0, base_h + gap, 2 * (base_h + gap)]
            xs = [0, 0, 0]
        graph = [f"color=c={color}:s={tw}x{th}:r={fps:.6f}:d={duration:.6f}[fxcanvas]", "[0:v]split=3[fxa][fxb][fxc]"]
        for index, name in enumerate(("fxa", "fxb", "fxc")):
            cw, ch = widths[index], heights[index]
            graph.append(f"[{name}]scale={cw}:{ch}:force_original_aspect_ratio=increase:flags=lanczos,crop={cw}:{ch}:(iw-{cw})/2:(ih-{ch})/2,setsar=1,format=yuv444p[{name}s]")
        graph += [
            f"[fxcanvas][fxas]overlay={xs[0]}:{ys[0]}:format=auto:shortest=1[fxo1]",
            f"[fxo1][fxbs]overlay={xs[1]}:{ys[1]}:format=auto:shortest=1[fxo2]",
            f"[fxo2][fxcs]overlay={xs[2]}:{ys[2]}:format=auto:shortest=1,setsar=1,format=yuv420p[vout]",
        ]
        info.update({"triptych_axis": axis, "copy_width": widths[0], "copy_height": heights[0], "copy_widths": widths, "copy_heights": heights, "positions": list(zip(xs, ys)), "gap": gap, "seamless": gap == 0})
        return graph, info

    def render(self, job_id: str, report: Progress, req: Any, cancel_check: Callable[[], bool] | None = None) -> dict[str, Any]:
        started = time.perf_counter()
        record = self.store.get(req.video_id)
        if not record or record.get("kind") != "video":
            raise ReframeError("找不到视频素材，请先上传或选择视频")
        source = Path(record["path"])
        if not source.exists():
            raise ReframeError("源视频文件已不存在，请重新上传")
        meta = self._probe(source)
        tw, th = self._even(req.target_width), self._even(req.target_height)
        meta["_source_path"] = str(source)
        report(3.0, "分析源视频", f"{meta['width']}×{meta['height']} · {meta['fps']:.3g} FPS · {meta['duration']:.2f} 秒")
        split_records: list[tuple[dict[str, Any], Path, dict[str, Any]]] = []
        if req.layout == "split_screen":
            ids = list(dict.fromkeys([req.video_id, *req.video_ids]))
            if len(ids) != 3:
                raise ReframeError("三片分屏需要选择3段不同的视频")
            for vid in ids:
                rec = self.store.get(vid)
                if not rec or rec.get("kind") != "video":
                    raise ReframeError("分屏素材中有视频已失效，请重新选择")
                path = Path(rec["path"])
                split_records.append((rec, path, self._probe(path)))
            graph, layout_info = self._split_filters(split_records, req, tw, th)
            meta["duration"] = min(float(m["duration"]) for _, _, m in split_records)
            meta["audio_codec"] = split_records[0][2].get("audio_codec")
        else:
            graph, layout_info = self._build_filters(req, meta, tw, th)
        work_dir = self.settings.jobs_dir / job_id / "work"
        work_dir.mkdir(parents=True, exist_ok=True)
        out_dir = mode_day_dir(self.settings, "reframe")
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"jx_reframe_{stamp}_{job_id[-6:]}.mp4"
        output = out_dir / filename
        fc_path = work_dir / "reframe_filters.txt"
        fc_path.write_text(";\n".join(graph), encoding="utf-8")
        ffmpeg = shutil.which(self.settings.ffmpeg_bin) or self.settings.ffmpeg_bin
        args: list[str] = [ffmpeg, "-hide_banner", "-y", "-nostdin", "-loglevel", "warning", "-progress", "pipe:1", "-nostats", "-i", str(source)]
        if split_records:
            for _rec, path, _m in split_records[1:]:
                args += ["-i", str(path)]
        args += ["-filter_complex_script", str(fc_path), "-map", "[vout]", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]
        args += ["-c:a", "copy"] if meta.get("audio_codec") == "aac" else ["-c:a", "aac", "-b:a", "192k"]
        args += ["-movflags", "+faststart", "-t", f"{meta['duration']:.4f}", "-max_muxing_queue_size", "1024", str(output)]
        (work_dir / "reframe_args.json").write_text(json.dumps({"args": args, "source": meta, "request": req.model_dump()}, ensure_ascii=False, indent=2), encoding="utf-8")
        label = LAYOUT_LABELS[req.layout]
        report(6.0, "重构画幅", f"{label} · {meta['width']}×{meta['height']} → {tw}×{th}")
        try:
            proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1, cwd=str(self.settings.project_root))
        except FileNotFoundError as exc:
            raise ReframeError("未找到FFmpeg，无法进行画幅重构") from exc
        tail: list[str] = []
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            if cancel_check and cancel_check():
                proc.terminate()
                try:
                    proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=4)
                output.unlink(missing_ok=True)
                raise TaskCancelled("画幅重构已取消")
            line = raw_line.strip()
            if line.startswith(("out_time_us=", "out_time_ms=")):
                try:
                    cur = float(line.split("=", 1)[1]) / 1_000_000.0
                    report(6.0 + 88.0 * min(1.0, max(0.0, cur / max(meta["duration"], 0.01))), "重构画幅", f"{label} · {tw}×{th} · {meta['fps']:.3g} FPS")
                except ValueError:
                    pass
            elif not line.startswith(("frame=", "fps=", "stream_0_", "bitrate=", "total_size=", "out_time_", "dup_frames=", "drop_frames=", "speed=", "progress=")):
                tail.append(line)
                if len(tail) > 36:
                    tail = tail[-36:]
        code = proc.wait()
        if code != 0 or not output.exists() or output.stat().st_size < 2048:
            output.unlink(missing_ok=True)
            detail = "\n".join(tail[-12:]) if tail else f"FFmpeg退出码 {code}"
            raise ReframeError("画幅重构渲染失败：" + detail[-1000:])
        report(97.0, "校验成片", "读取输出尺寸并登记为可复用素材")
        out_meta = self._probe(output)
        asset = self.store.register_local_media(output, "video")
        result = {
            "kind": "reframe", "filename": filename, "video_url": output_url(self.settings, output), "output_relpath": output.relative_to(self.settings.outputs_dir).as_posix(), "output_folder": out_dir.relative_to(self.settings.outputs_dir).as_posix(), "asset_id": asset["id"],
            "size_bytes": output.stat().st_size, "duration": out_meta["duration"], "elapsed_seconds": round(time.perf_counter() - started, 2),
            "width": out_meta["width"], "height": out_meta["height"], "fps": out_meta["fps"], "video_codec": out_meta["video_codec"], "audio_codec": out_meta["audio_codec"],
            "source_video_id": req.video_id, "source_filename": record["filename"], "source_width": meta["width"], "source_height": meta["height"], "source_duration": meta["duration"],
            "layout": req.layout, "layout_label": label, "target_width": tw, "target_height": th,
            "background_color": req.background_color, "blur_sigma": req.blur_sigma if req.layout == "blur" else None,
            "background_dim": req.background_dim if req.layout == "blur" else None, "background_saturation": req.background_saturation if req.layout == "blur" else None,
            **layout_info,
        }
        return result
