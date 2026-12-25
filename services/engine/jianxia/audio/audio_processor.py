from __future__ import annotations

import json
import math
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

from ..assets import AssetStore
from ..core.config import Settings
from ..core.output_paths import mode_day_dir, output_url
from ..jobs.manager import TaskCancelled
from ..schemas.features import AudioFileOut, AudioProcessRequest, AudioProcessResult
from .beat_analyzer import SAMPLE_RATE, BeatAnalyzer

Progress = Callable[[float, str, str], None]


class AudioProcessError(RuntimeError):
    pass


class AudioProcessor:
    """Real FFmpeg / librosa audio toolbox powering the nine operator modes."""

    def __init__(self, settings: Settings, store: AssetStore, analyzer: BeatAnalyzer):
        self.settings = settings
        self.store = store
        self.analyzer = analyzer

    def process(self, job_id: str, report: Progress, req: AudioProcessRequest, cancel_check: Callable[[], bool] | None = None) -> dict[str, Any]:
        started = time.perf_counter()
        is_cancelled = lambda: bool(cancel_check and cancel_check())  # noqa: E731
        rec = self.store.get(req.audio_id)
        if not rec or rec.get("kind") != "audio":
            raise AudioProcessError("找不到音频素材，请重新选择或上传音频")
        source = Path(rec["path"])
        if not source.exists():
            raise AudioProcessError("音频源文件已不存在")
        info = self._probe(source)
        input_duration = float(info.get("duration") or 0.0)
        if input_duration <= 0:
            raise AudioProcessError("读取不到音频时长")

        out_dir = mode_day_dir(self.settings, "audio-tool") / job_id
        out_dir.mkdir(parents=True, exist_ok=True)
        log: list[str] = []
        report(5.0, "读取音频", f"{rec['filename']} · {input_duration:.2f} 秒")
        if is_cancelled():
            raise TaskCancelled("任务已取消")

        if req.mode == "smart_split":
            outputs, filters, removed = self._smart_split(report, req, source, input_duration, out_dir, job_id, rec["filename"], is_cancelled, log)
        else:
            outputs, filters, removed = self._filter_process(report, req, source, input_duration, info, out_dir, job_id, rec["filename"], is_cancelled, log)
        output_duration = outputs[0].duration if outputs else None
        elapsed = round(time.perf_counter() - started, 2)
        report(98.0, "校验输出", f"已生成 {len(outputs)} 个音频文件")
        result = AudioProcessResult(
            job_id=job_id, mode=req.mode, title=rec["filename"], engine="FFmpeg 8 filters + librosa" if req.mode == "smart_split" else "FFmpeg audio filters",
            output_format=req.output_format, outputs=outputs, elapsed_seconds=elapsed, applied_filters=filters,
            input_duration=round(input_duration, 3), output_duration=output_duration,
            removed_silence_seconds=removed, log=log,
        ).model_dump()
        return result

    def _output_args(self, req: AudioProcessRequest, sample_rate: int) -> list[str]:
        fmt = req.output_format
        args = ["-ar", str(sample_rate), "-vn", "-map_metadata", "-1"]
        if fmt == "mp3":
            args += ["-c:a", "libmp3lame", "-b:a", req.mp3_bitrate]
        elif fmt == "wav":
            args += ["-c:a", "pcm_s16le"]
        elif fmt == "ogg":
            args += ["-c:a", "libvorbis", "-q:a", "5"]
        elif fmt == "flac":
            args += ["-c:a", "flac", "-compression_level", "5"]
        return args

    def _filter_process(self, report, req: AudioProcessRequest, source: Path, input_duration: float, info: dict[str, Any], out_dir: Path, job_id: str, title: str, is_cancelled, log: list[str]):
        start = max(0.0, float(req.start_time or 0.0))
        end = input_duration if req.end_time is None else min(input_duration, float(req.end_time))
        if end <= start:
            raise AudioProcessError("结束时间必须大于开始时间")
        if start >= input_duration:
            raise AudioProcessError("开始时间超过了音频总时长")
        duration = max(0.05, end - start)
        filters: list[str] = []
        labels: list[str] = []
        mode = req.mode

        if mode in {"composite", "trim", "volume", "fade"}:
            if mode in {"composite", "volume", "fade"}:
                vol = max(-30.0, min(30.0, req.volume_db))
                if abs(vol) > 1e-6 and mode in {"composite", "volume"}:
                    filters.append(f"volume={vol:.2f}dB")
                    labels.append(f"volume={vol:.2f}dB")
                if mode in {"composite", "fade"}:
                    fi = min(req.fade_in, duration * 0.45)
                    fo = min(req.fade_out, duration * 0.45)
                    if fi > 0.005:
                        filters.append(f"afade=t=in:st=0:d={fi:.3f}")
                        labels.append(f"fade_in={fi:.2f}s")
                    if fo > 0.005:
                        filters.append(f"afade=t=out:st={max(0.0, duration - fo):.3f}:d={fo:.3f}")
                        labels.append(f"fade_out={fo:.2f}s")
                if req.normalize and mode in {"composite", "volume"}:
                    filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")
                    filters.append(f"aresample={info.get('sample_rate', 44100)}")
                    labels.append("loudnorm=-16LUFS")
            labels.insert(0, "atrim" if start > 0.001 or req.end_time is not None else "full")
        elif mode == "silence_remove":
            filters.append(
                f"silenceremove=start_periods=1:start_duration=0.08:start_threshold={req.silence_db:.1f}dB:"
                f"stop_periods=-1:stop_duration=0.22:stop_threshold={req.silence_db:.1f}dB:detection=rms"
            )
            labels.append(f"silenceremove threshold={req.silence_db:.1f}dB")
        elif mode == "pitch_tempo":
            pitch_ratio = 2.0 ** (req.pitch_semitones / 12.0)
            filters.append(f"rubberband=tempo={req.tempo:.4f}:pitch={pitch_ratio:.6f}:transients=crisp")
            labels.append(f"rubberband tempo={req.tempo:.2f}x pitch={req.pitch_semitones:+.1f}st")
        elif mode == "effects":
            effect_map = {
                "reverb": ("aecho=0.8:0.88:60|120:0.35|0.2", "studio_reverb"),
                "echo": ("aecho=0.8:0.9:220|330:0.4|0.22", "stereo_echo"),
                "chorus": ("chorus=0.6:0.9:50|60:0.4|0.32:0.25|0.4:2|1.3", "chorus"),
                "warm": ("bass=g=4:f=110,treble=g=-1:f=6000,acompressor=threshold=0.125:ratio=2.5:attack=15:release=180", "warm_bus"),
            }
            fx, label = effect_map[req.effect]
            filters.append(fx)
            labels.append(f"effect={label}")
        elif mode == "denoise":
            filters.append(f"highpass=f=55,afftdn=nr={req.denoise_strength:.1f}:nf=-42:tn=1")
            labels.append(f"afftdn nr={req.denoise_strength:.1f}dB")
        else:
            filters.append("anull")
            labels.append(mode)

        output_name = f"jx_{mode}_{job_id[-6:]}.{req.output_format}"
        output_path = out_dir / output_name
        ffmpeg = shutil.which(self.settings.ffmpeg_bin) or self.settings.ffmpeg_bin
        if not filters:
            filters.append("anull")
        args = [ffmpeg, "-hide_banner", "-y", "-nostdin", "-loglevel", "error"]
        if start > 0.0005:
            args += ["-ss", f"{start:.4f}"]
        if req.end_time is not None or start > 0.0005:
            args += ["-t", f"{duration:.4f}"]
        args += ["-i", str(source), "-af", ",".join(filters)]
        args += self._output_args(req, int(info.get("sample_rate") or 44100))
        args += [str(output_path)]
        log.append("mode=" + mode)
        log.append("filter_chain=" + ",".join(filters))
        report(22.0, "音频处理中", " · ".join(labels))
        self._run_ffmpeg(args, is_cancelled, log)
        if not output_path.exists() or output_path.stat().st_size < 64:
            raise AudioProcessError("FFmpeg 未生成有效的音频输出")
        out_info = self._probe(output_path)
        out_duration = round(float(out_info.get("duration") or duration), 3)
        removed = round(max(0.0, (end - start) - out_duration), 3) if mode == "silence_remove" else None
        outputs = [AudioFileOut(filename=output_name, url=output_url(self.settings, output_path), size=output_path.stat().st_size, duration=out_duration)]
        log.append(f"output={output_name} duration={out_duration}s size={output_path.stat().st_size}")
        report(94.0, "处理完成", f"{output_name} · {out_duration:.2f} 秒 · {req.output_format.upper()}")
        return outputs, labels, removed

    def _smart_split(self, report, req: AudioProcessRequest, source: Path, input_duration: float, out_dir: Path, job_id: str, title: str, is_cancelled, log: list[str]):
        import librosa
        report(12.0, "智能分析停顿", "librosa 能量分割 · 正在定位自然停顿")
        signal = self.analyzer.decode_audio(source)
        if is_cancelled():
            raise TaskCancelled("任务已取消")
        intervals = librosa.effects.split(signal, top_db=req.split_top_db, frame_length=2048, hop_length=512)
        sr = SAMPLE_RATE
        spans = [(float(a) / sr, float(b) / sr) for a, b in intervals]
        spans = [(a, b) for a, b in spans if b - a >= req.min_segment_seconds and a < input_duration]
        if not spans:
            spans = [(0.0, input_duration)]
        spans = spans[:48]
        log.append(f"smart_split intervals={len(spans)} top_db={req.split_top_db} min={req.min_segment_seconds}s")
        ffmpeg = shutil.which(self.settings.ffmpeg_bin) or self.settings.ffmpeg_bin
        outputs: list[AudioFileOut] = []
        for idx, (a, b) in enumerate(spans, start=1):
            if is_cancelled():
                raise TaskCancelled("任务已取消")
            name = f"jx_split_{job_id[-6:]}_part{idx:03d}.{req.output_format}"
            target = out_dir / name
            args = [ffmpeg, "-hide_banner", "-y", "-nostdin", "-loglevel", "error", "-ss", f"{a:.4f}", "-t", f"{b - a:.4f}", "-i", str(source), "-vn"]
            args += self._output_args(req, 44100)
            args += [str(target)]
            report(15.0 + 78.0 * ((idx - 1) / len(spans)), "智能分割导出", f"第 {idx} / {len(spans)} 段 · {a:.1f}s → {b:.1f}s")
            self._run_ffmpeg(args, is_cancelled, log)
            dur = round(float(self._probe(target).get("duration") or (b - a)), 3)
            outputs.append(AudioFileOut(filename=name, url=output_url(self.settings, target), size=target.stat().st_size, duration=dur))
        return outputs, [f"librosa.effects.split top_db={req.split_top_db}", f"min_segment={req.min_segment_seconds}s"], None

    def _run_ffmpeg(self, args: list[str], is_cancelled, log: list[str]) -> None:
        if is_cancelled():
            raise TaskCancelled("任务已取消")
        try:
            proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except FileNotFoundError as exc:
            raise AudioProcessError("未找到 FFmpeg，请确认 PATH 配置") from exc
        deadline = time.perf_counter() + 900
        while proc.poll() is None:
            if is_cancelled():
                proc.terminate()
                try:
                    proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=4)
                raise TaskCancelled("音频处理已取消，FFmpeg 进程已停止")
            if time.perf_counter() > deadline:
                proc.kill()
                proc.wait(timeout=4)
                raise AudioProcessError("音频处理超时")
            time.sleep(0.1)
        _out, err = proc.communicate()
        if proc.returncode != 0:
            detail = err.decode("utf-8", errors="replace").strip().splitlines()
            msg = detail[-1][:500] if detail else f"FFmpeg 退出码 {proc.returncode}"
            raise AudioProcessError("FFmpeg 音频处理失败：" + msg)

    def _probe(self, path: Path) -> dict[str, Any]:
        ffprobe = shutil.which(self.settings.ffprobe_bin) or self.settings.ffprobe_bin
        cmd = [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=False)
        if proc.returncode != 0:
            return {}
        try:
            raw = json.loads(proc.stdout.decode("utf-8", errors="replace"))
        except Exception:
            return {}
        info: dict[str, Any] = {}
        try:
            info["duration"] = float(raw.get("format", {}).get("duration") or 0.0)
        except Exception:
            info["duration"] = 0.0
        for stream in raw.get("streams", []):
            if stream.get("codec_type") == "audio":
                info["sample_rate"] = int(stream.get("sample_rate") or 44100)
                info["channels"] = int(stream.get("channels") or 2)
                info["codec"] = stream.get("codec_name")
                if not info.get("duration"):
                    try:
                        info["duration"] = float(stream.get("duration") or 0.0)
                    except Exception:
                        pass
                break
        return info
