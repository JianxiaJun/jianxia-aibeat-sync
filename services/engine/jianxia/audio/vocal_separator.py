from __future__ import annotations

import threading
import time
import subprocess
import shutil
from pathlib import Path
from typing import Any, Callable

from ..assets import AssetStore
from ..core.config import Settings
from ..core.output_paths import mode_day_dir, output_url
from ..core.device import DeviceManager
from ..core.model_fetch import DEMUCS_HTDEMUCS, ensure_model
from ..jobs.manager import TaskCancelled
from ..schemas.features import AudioFileOut, VocalSegmentOut, VocalSeparateRequest, VocalSeparateResult

Progress = Callable[[float, str, str], None]


class VocalSeparationError(RuntimeError):
    pass


class VocalSeparator:
    """Demucs htdemucs (MIT) two-stem separation on CUDA when available, else CPU."""

    def __init__(self, settings: Settings, store: AssetStore, devices: DeviceManager | None = None):
        self.settings = settings
        self.store = store
        self.devices = devices or DeviceManager(settings)
        self._model = None
        self.model_device: str | None = None
        self.warmup_ms: int | None = None
        self.warmup_done = False
        self.warmup_error: str | None = None
        self._lock = threading.RLock()

    @property
    def model_loaded(self) -> bool:
        return self._model is not None

    def _ensure_model(self, device: str | None = None):
        device = device or self.devices.device
        if self._model is not None and self.model_device == device:
            return self._model
        if self._model is not None and self.model_device != device:
            self._model = None
            self.model_device = None
        import torch
        from demucs.pretrained import get_model

        ensure_model(self.settings.models_dir, DEMUCS_HTDEMUCS)
        hub_dir = self.settings.models_dir / "torchhub"
        hub_dir.mkdir(parents=True, exist_ok=True)
        torch.hub.set_dir(str(hub_dir))
        self._model = get_model("htdemucs")
        self._model.eval()
        self._model.to(device)
        self.model_device = device
        return self._model

    def _decode_audio(self, source: Path, samplerate: int, channels: int):
        """FFmpeg float32 decode; deliberately avoids torchaudio/demucs.audio ABI coupling."""
        import numpy as np
        import torch
        ffmpeg = shutil.which(self.settings.ffmpeg_bin) or self.settings.ffmpeg_bin
        cmd = [
            ffmpeg, "-v", "error", "-nostdin", "-i", str(source), "-vn", "-map", "0:a:0",
            "-ac", str(channels), "-ar", str(samplerate), "-f", "f32le", "-acodec", "pcm_f32le", "pipe:1",
        ]
        try:
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300, check=False)
        except FileNotFoundError as exc:
            raise VocalSeparationError("未找到 FFmpeg，无法解码人声分离源音频") from exc
        except subprocess.TimeoutExpired as exc:
            raise VocalSeparationError("音频解码超时") from exc
        if proc.returncode != 0:
            detail = proc.stderr.decode("utf-8", errors="replace").strip().splitlines()
            raise VocalSeparationError("音频解码失败：" + (detail[-1][:240] if detail else "未知格式错误"))
        data = np.frombuffer(proc.stdout, dtype="<f4")
        if data.size < channels:
            raise VocalSeparationError("音频文件中没有可解码的音轨")
        usable = (data.size // channels) * channels
        wav = np.ascontiguousarray(data[:usable].reshape(-1, channels).T.astype(np.float32, copy=True))
        return torch.from_numpy(wav)

    def _drop_gpu_model(self) -> None:
        self._model = None
        self.model_device = None
        try:
            import gc
            import torch
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:  # noqa: BLE001
            pass

    def warmup(self) -> bool:
        """Warm CUDA kernels off the request path. CPU installations stay lazy."""
        if not self.devices.is_cuda:
            self.warmup_done = True
            return True
        try:
            with self._lock:
                import torch
                from demucs.apply import apply_model
                started = time.perf_counter()
                model = self._ensure_model(self.devices.device)
                dummy = torch.zeros((1, model.audio_channels, model.samplerate * 3), dtype=torch.float32)
                try:
                    with torch.inference_mode():
                        apply_model(model, dummy.to(self.devices.device), device=self.devices.device, shifts=1, split=True, overlap=0.25, progress=False, num_workers=0)
                except Exception as exc:
                    if not self.devices.mark_runtime_fallback("Demucs", exc):
                        raise
                    self._drop_gpu_model()
                    model = self._ensure_model(self.devices.device)
                    with torch.inference_mode():
                        out = apply_model(model, dummy, device=self.devices.device, shifts=1, split=True, overlap=0.25, progress=False, num_workers=0)
                    del out
                self.warmup_ms = int((time.perf_counter() - started) * 1000)
                self.warmup_done = True
                return True
        except Exception as exc:  # noqa: BLE001
            self.warmup_error = f"{exc.__class__.__name__}: {exc}"
            self.warmup_done = True
            return False

    def _infer_cancellable(self, model_obj, mix, target_device: str, is_cancelled: Callable[[], bool], report: Progress):
        import torch
        from demucs.apply import apply_model

        if is_cancelled():
            raise TaskCancelled("任务已取消")
        length = int(mix.shape[-1])
        samplerate = int(model_obj.samplerate)
        if hasattr(model_obj, "max_allowed_segment") and model_obj.max_allowed_segment != float("inf"):
            segment_seconds = float(model_obj.max_allowed_segment)
        elif getattr(model_obj, "models", None):
            segment_seconds = float(getattr(model_obj.models[0], "segment", 7.8) or 7.8)
        else:
            segment_seconds = float(getattr(model_obj, "segment", 7.8) or 7.8)
        # One model segment per call so cancel can land between windows. BagOfModels has no .segment.
        window = max(samplerate, int(segment_seconds * samplerate))
        if length <= window:
            with torch.inference_mode():
                result = apply_model(
                    model_obj, mix[None].to(target_device), device=target_device,
                    shifts=1, split=True, overlap=0.25, progress=False, num_workers=0,
                )[0]
            if is_cancelled():
                raise TaskCancelled("任务已取消")
            return result.detach().to("cpu")

        overlap = max(1, window // 4)
        hop = max(1, window - overlap)
        starts: list[int] = []
        cursor = 0
        while True:
            starts.append(cursor)
            if cursor + window >= length:
                break
            cursor += hop
        pieces: list[tuple[int, Any]] = []
        for index, start in enumerate(starts):
            if is_cancelled():
                raise TaskCancelled("任务已取消")
            end = min(length, start + window)
            chunk = mix[..., start:end]
            with torch.inference_mode():
                part = apply_model(
                    model_obj, chunk[None].to(target_device), device=target_device,
                    shifts=1, split=True, overlap=0.25, progress=False, num_workers=0,
                )[0]
            pieces.append((start, part.detach().to("cpu")))
            report(
                18.0 + 62.0 * (index + 1) / len(starts),
                "AI 正在分离人声与伴奏",
                f"分段 {index + 1}/{len(starts)} · 可中途停止",
            )
            if end >= length:
                break
        sources = int(pieces[0][1].shape[0])
        channels = int(pieces[0][1].shape[1])
        out = torch.zeros(sources, channels, length)
        weight = torch.zeros(length)
        fade = max(1, overlap // 2)
        for start, part in pieces:
            span = int(part.shape[-1])
            ramp = torch.ones(span)
            edge = min(fade, span // 2)
            if edge > 1 and start > 0:
                ramp[:edge] = torch.linspace(0.0, 1.0, edge)
            if edge > 1 and start + span < length:
                ramp[-edge:] = torch.linspace(1.0, 0.0, edge)
            out[..., start:start + span] += part * ramp
            weight[start:start + span] += ramp
        out = out / weight.clamp_min(1e-6)
        if is_cancelled():
            raise TaskCancelled("任务已取消")
        return out

    def separate(self, job_id: str, report: Progress, req: VocalSeparateRequest, cancel_check: Callable[[], bool] | None = None) -> dict[str, Any]:
        started = time.perf_counter()
        is_cancelled = lambda: bool(cancel_check and cancel_check())  # noqa: E731
        rec = self.store.get(req.audio_id)
        if not rec or rec.get("kind") != "audio":
            raise VocalSeparationError("找不到音频素材，请先上传音乐")
        source = Path(rec["path"])
        if not source.exists():
            raise VocalSeparationError("音频源文件已不存在")
        if is_cancelled():
            raise TaskCancelled("任务已取消")

        import torch
        import numpy as np
        import soundfile as sf

        self.devices.resolve()
        device = self.devices.device
        device_label = f"CUDA GPU · {self.devices.device_name}" if self.devices.is_cuda else "CPU"
        report(4.0, "加载 Demucs 模型", f"htdemucs · {device_label} · 权重已缓存到本机")
        with self._lock:
            try:
                model = self._ensure_model(device)
            except Exception as exc:
                if not self.devices.mark_runtime_fallback("Demucs", exc):
                    raise VocalSeparationError(f"Demucs 模型加载失败：{exc}") from exc
                self._drop_gpu_model()
                device = self.devices.device
                device_label = "CPU · GPU 异常后自动回退"
                report(8.0, "GPU 模型加载异常 · 自动回退 CPU", "已清理显存占用，正在 CPU 上加载 Demucs")
                model = self._ensure_model(device)
            if is_cancelled():
                raise TaskCancelled("任务已取消")
            report(12.0, "读取并重采样音频", f"{rec['filename']} · {model.samplerate} Hz · {model.audio_channels} 声道")
            wav = self._decode_audio(source, model.samplerate, model.audio_channels)
            ref = wav.mean(0)
            mean = ref.mean()
            std = ref.std().clamp_min(1e-8)
            normalized = (wav - mean) / std
            report(18.0, "AI 正在分离人声与伴奏", f"Demucs Hybrid Transformer · {device_label} · 正在推理，请保持窗口开启")
            inference_started = time.perf_counter()

            def infer(model_obj, target_device: str):
                return self._infer_cancellable(model_obj, normalized, target_device, is_cancelled, report)

            try:
                sources = infer(model, device)
            except TaskCancelled:
                raise
            except Exception as exc:
                if is_cancelled():
                    raise TaskCancelled("任务已取消") from exc
                if not self.devices.mark_runtime_fallback("Demucs", exc):
                    raise VocalSeparationError(f"Demucs 推理失败：{exc}") from exc
                self._drop_gpu_model()
                device = self.devices.device
                device_label = "CPU · GPU 异常后自动回退"
                report(30.0, "GPU 推理异常 · 自动回退 CPU", "已清理显存占用，正在使用 CPU 重试本次分离")
                model = self._ensure_model(device)
                try:
                    sources = infer(model, device)
                except TaskCancelled:
                    raise
            inference_ms = int((time.perf_counter() - inference_started) * 1000)
            if self.devices.is_cuda:
                torch.cuda.empty_cache()
            sources = sources * std + mean
        if is_cancelled():
            raise TaskCancelled("任务已取消")
        report(82.0, "整理 Vocals / No Vocals 音轨", "识别人声轨并混合鼓、贝斯与其他伴奏")
        names = list(model.sources)
        if "vocals" not in names:
            raise VocalSeparationError(f"模型未提供 vocals 轨：{names}")
        vocals = sources[names.index("vocals")]
        accompaniment = torch.zeros_like(vocals)
        for i, name in enumerate(names):
            if name != "vocals":
                accompaniment += sources[i]
        duration = float(wav.shape[-1]) / float(model.samplerate)

        out_dir = mode_day_dir(self.settings, "vocal") / job_id
        out_dir.mkdir(parents=True, exist_ok=True)
        out_format = req.output_format
        bitrate = req.bitrate if out_format == "mp3" else None
        ffmpeg_export = shutil.which(self.settings.ffmpeg_bin) or self.settings.ffmpeg_bin
        def save_stem(tensor, base_target: Path) -> Path:
            # torchaudio 2.11 routes save() through TorchCodec; libsndfile writes the stems directly.
            data = tensor.detach().cpu().float().numpy().T
            peak = float(np.max(np.abs(data))) if data.size else 0.0
            if peak > 0.995:
                data = data * (0.985 / peak)
            target = base_target.with_suffix("." + out_format)
            if out_format == "wav":
                sf.write(str(target), np.clip(data, -1.0, 1.0), model.samplerate, subtype="PCM_16")
                return target
            pcm = base_target.with_suffix(".tmp-export.wav")
            sf.write(str(pcm), np.clip(data, -1.0, 1.0), model.samplerate, subtype="PCM_16")
            try:
                codec = ["-c:a", "flac", "-compression_level", "5"] if out_format == "flac" else ["-c:a", "libmp3lame", "-b:a", f"{bitrate}k"]
                made = subprocess.run([ffmpeg_export, "-hide_banner", "-y", "-loglevel", "error", "-i", str(pcm), "-vn", *codec, str(target)], capture_output=True)
                if made.returncode != 0 or not target.exists():
                    raise VocalSeparationError(f"导出 {out_format.upper()} 失败：" + made.stderr.decode("utf-8", errors="replace")[-300:])
            finally:
                pcm.unlink(missing_ok=True)
            return target

        vocals_path = save_stem(vocals, out_dir / "vocals")
        acc_path = save_stem(accompaniment, out_dir / "no_vocals")
        base = output_url(self.settings, out_dir)
        vocals_out = AudioFileOut(filename=vocals_path.name, url=f"{base}/{vocals_path.name}", size=vocals_path.stat().st_size, duration=round(duration, 3))
        acc_out = AudioFileOut(filename=acc_path.name, url=f"{base}/{acc_path.name}", size=acc_path.stat().st_size, duration=round(duration, 3))

        segments: list[VocalSegmentOut] = []
        split = float(req.split_seconds)
        if split > 0.05:
            report(88.0, "按固定时长切片", f"每段 {split:g} 秒 · 同时输出人声与伴奏片段")
            seg_dir = out_dir / "segments"
            seg_dir.mkdir(parents=True, exist_ok=True)
            total_samples = wav.shape[-1]
            step = int(round(split * model.samplerate))
            idx = 1
            pos = 0
            while pos < total_samples:
                end = min(total_samples, pos + step)
                v_chunk = vocals[..., pos:end]
                a_chunk = accompaniment[..., pos:end]
                v_path = save_stem(v_chunk, seg_dir / f"vocals_part{idx:03d}")
                a_path = save_stem(a_chunk, seg_dir / f"no_vocals_part{idx:03d}")
                v_name = v_path.name
                a_name = a_path.name
                seg_start = round(pos / model.samplerate, 3)
                seg_end = round(end / model.samplerate, 3)
                segments.append(VocalSegmentOut(
                    index=idx, start=seg_start, end=seg_end,
                    vocals=AudioFileOut(filename=v_name, url=f"{base}/segments/{v_name}", size=v_path.stat().st_size, duration=round(seg_end - seg_start, 3)),
                    accompaniment=AudioFileOut(filename=a_name, url=f"{base}/segments/{a_name}", size=a_path.stat().st_size, duration=round(seg_end - seg_start, 3)),
                ))
                pos = end
                idx += 1

        elapsed = round(time.perf_counter() - started, 2)
        title = Path(rec["filename"]).stem
        report(98.0, "分离完成", f"Vocals / No Vocals 已生成 · {len(segments)} 组切片" if segments else "Vocals / No Vocals 已生成")
        return VocalSeparateResult(
            job_id=job_id, title=title, duration=round(duration, 3), vocals=vocals_out, accompaniment=acc_out,
            split_seconds=split, segments=segments, engine="demucs-htdemucs", elapsed_seconds=elapsed, directory=str(out_dir), output_format=out_format, bitrate=bitrate,
            **self.devices.result_meta, inference_ms=inference_ms,
        ).model_dump()
