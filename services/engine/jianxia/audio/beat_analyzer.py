from __future__ import annotations

import json
import logging
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np

from ..core.config import Settings
from ..core.device import DeviceManager
from ..core.model_fetch import BEAT_THIS, ensure_model
from ..schemas.api import AnalysisResult, BeatPoint

log = logging.getLogger("jianxia.audio")

SAMPLE_RATE = 22050
HOP_LENGTH = 512
PREVIEW_PEAKS = 720


class AnalysisError(RuntimeError):
    """Raised when audio cannot be decoded or no rhythmic information is found."""


class BeatAnalyzer:
    """Real beat analysis.

    Primary model: Beat This! final0 (MIT, CPJKU Linz) running locally on PyTorch.
    Fallback: librosa dynamic beat tracker when the neural runtime is unavailable.
    """

    def __init__(self, settings: Settings, devices: DeviceManager | None = None):
        self.settings = settings
        self.devices = devices or DeviceManager(settings)
        self.devices.resolve()
        self.model = None
        self.model_device: str | None = None
        self.model_error: str | None = None
        self.model_load_ms: int | None = None
        self.warmup_ms: int | None = None
        self.warmup_done = False
        self._model_lock = threading.RLock()
        self._cache: dict[str, dict[str, Any]] = {}
        self._cache_lock = threading.RLock()
        self.checkpoint = settings.models_dir / "beat_this-final0.ckpt"

    @property
    def model_present(self) -> bool:
        return self.checkpoint.exists() and self.checkpoint.stat().st_size > 50_000_000

    def warmup(self) -> bool:
        """Load the neural model once in the background; failures fall back to librosa."""
        if not self.model_present:
            try:
                ensure_model(self.settings.models_dir, BEAT_THIS)
            except Exception as exc:  # noqa: BLE001
                self.model_error = f"Beat This 权重下载失败，将使用 librosa 节拍跟踪：{exc}"
                return False
        if not self.model_present:
            self.model_error = "Beat This 权重未安装，将使用 librosa 节拍跟踪"
            return False
        try:
            with self._model_lock:
                model = self._ensure_model()
                if self.devices.is_cuda:
                    # The first CUDA forward pays one-off kernel/JIT initialisation
                    # (often 10-20s). Do it here while the UI is still booting so the
                    # operator's first real analysis uses the warmed fast path.
                    started = time.perf_counter()
                    dummy = np.zeros(SAMPLE_RATE * 4, dtype=np.float32)
                    try:
                        import torch
                        with torch.inference_mode():
                            model(dummy, SAMPLE_RATE)
                    except Exception as exc:
                        if not self._fallback_to_cpu(exc):
                            raise
                        # CPU retry is cheap; warm it as well.
                        model = self._ensure_model()
                        with torch.inference_mode():
                            model(dummy, SAMPLE_RATE)
                    self.warmup_ms = int((time.perf_counter() - started) * 1000)
                    log.info("Beat This warmup finished in %d ms on %s", self.warmup_ms, self.model_device)
                self.warmup_done = True
            return True
        except Exception as exc:  # noqa: BLE001
            self.model_error = f"{exc.__class__.__name__}: {exc}"
            log.warning("Beat This unavailable, librosa fallback stays active: %s", self.model_error)
            return False

    def _ensure_model(self):
        device = self.devices.device
        if self.model is not None and self.model_device == device:
            return self.model
        if self.model is not None and self.model_device != device:
            self.model = None
        # Import lazily: uvicorn can boot and serve health/UI even while torch warms up.
        import torch

        torch.set_num_threads(max(1, min(8, (torch.get_num_threads() or 4))))
        from beat_this.inference import Audio2Beats

        started = time.perf_counter()
        self.model = Audio2Beats(
            checkpoint_path=str(self.checkpoint),
            device=device,
            float16=False,
            dbn=False,
        )
        self.model_device = device
        self.model_load_ms = int((time.perf_counter() - started) * 1000)
        log.info("Beat This final0 loaded in %d ms on %s", self.model_load_ms, device)
        return self.model

    def _fallback_to_cpu(self, exc: BaseException) -> bool:
        if not self.devices.mark_runtime_fallback("Beat This", exc):
            return False
        self.model = None
        self.model_device = None
        try:
            import gc
            import torch
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:  # noqa: BLE001
            pass
        return True

    def analyze(self, audio_id: str, path: Path, filename: str, mode: str = "beat") -> dict[str, Any]:
        key = f"{audio_id}:{mode}"
        with self._cache_lock:
            if key in self._cache:
                return self._cache[key]
            cache_file = self.settings.cache_dir / f"analysis_{audio_id}_{mode}.json"
            if cache_file.exists():
                try:
                    cached = json.loads(cache_file.read_text(encoding="utf-8"))
                    self._cache[key] = cached
                    return cached
                except Exception:
                    pass

        started = time.perf_counter()
        signal = self.decode_audio(path)
        duration = float(len(signal) / SAMPLE_RATE)
        if duration < 1.2:
            raise AnalysisError("音频过短（至少需要 1.2 秒）")
        if float(np.max(np.abs(signal))) < 1e-4:
            raise AnalysisError("音频几乎为静音，无法分析节拍")

        import librosa

        onset = librosa.onset.onset_strength(y=signal, sr=SAMPLE_RATE, hop_length=HOP_LENGTH)
        rms = librosa.feature.rms(y=signal, frame_length=2048, hop_length=HOP_LENGTH)[0]
        onset_n = self._normalize(np.asarray(onset, dtype=np.float64))
        rms_n = self._normalize(np.asarray(rms[: len(onset)], dtype=np.float64))

        beats: list[tuple[float, bool]] = []
        downbeats: list[float] = []
        engine = "beat_this-final0"
        warning: str | None = None
        inference_ms: int | None = None
        try:
            with self._model_lock:
                try:
                    model = self._ensure_model()
                    inference_started = time.perf_counter()
                    raw_beats, raw_downbeats = model(signal, SAMPLE_RATE)
                    inference_ms = int((time.perf_counter() - inference_started) * 1000)
                except Exception as exc:
                    if not self._fallback_to_cpu(exc):
                        raise
                    warning = self.devices.fallback_reason
                    model = self._ensure_model()
                    inference_started = time.perf_counter()
                    raw_beats, raw_downbeats = model(signal, SAMPLE_RATE)
                    inference_ms = int((time.perf_counter() - inference_started) * 1000)
                self.warmup_done = True
            beats = [(float(t), False) for t in np.asarray(raw_beats).reshape(-1)]
            downbeats = [float(t) for t in np.asarray(raw_downbeats).reshape(-1)]
            if len(beats) < 4:
                raise RuntimeError("Beat This 返回的拍点过少")
        except Exception as exc:  # noqa: BLE001
            self.model_error = f"{exc.__class__.__name__}: {exc}"
            warning = "Beat This 推理未完成，本轨由 librosa 动态节拍跟踪完成"
            log.warning("%s (%s)", warning, self.model_error)
            inference_started = time.perf_counter()
            tempo, beat_frames = librosa.beat.beat_track(
                onset_envelope=onset, sr=SAMPLE_RATE, hop_length=HOP_LENGTH, trim=False
            )
            inference_ms = int((time.perf_counter() - inference_started) * 1000)
            beat_times = librosa.frames_to_time(np.asarray(beat_frames), sr=SAMPLE_RATE, hop_length=HOP_LENGTH)
            beats = [(float(t), False) for t in beat_times]
            downbeats = [float(t) for i, t in enumerate(beat_times) if i % 4 == 0]
            engine = "librosa-dynamic"

        beats = [(t, False) for t, _ in beats if 0.0 <= t <= duration + 0.01]
        if len(beats) < 2:
            raise AnalysisError("未检测到稳定节拍，可以尝试切换「强鼓点」或更换节奏更清晰的音乐")
        beats.sort(key=lambda x: x[0])
        down_arr = np.asarray(sorted(downbeats), dtype=np.float64)

        beat_times = np.asarray([b[0] for b in beats], dtype=np.float64)
        max_frame = len(onset) - 1
        strength_list: list[float] = []
        for t in beat_times:
            frame = int(librosa.time_to_frames(float(t), sr=SAMPLE_RATE, hop_length=HOP_LENGTH))
            lo, hi = max(0, frame - 2), min(max_frame, frame + 2)
            onset_val = float(np.max(onset_n[lo : hi + 1])) if hi >= lo else 0.0
            rms_idx = min(len(rms_n) - 1, frame)
            rms_val = float(np.max(rms_n[max(0, rms_idx - 3) : min(len(rms_n), rms_idx + 4)]))
            if mode == "strong":
                score = 0.32 * onset_val + 0.68 * rms_val
            else:
                score = 0.68 * onset_val + 0.32 * rms_val
            if len(down_arr) and float(np.min(np.abs(down_arr - t))) < 0.055:
                score += 0.055 if mode == "strong" else 0.035
            strength_list.append(float(np.clip(score, 0.08, 0.985)))

        # Normalize strengths to a useful display range while preserving relative accents.
        strength_arr = np.asarray(strength_list, dtype=np.float64)
        p_lo, p_hi = np.percentile(strength_arr, 4), np.percentile(strength_arr, 98)
        if p_hi - p_lo > 1e-5:
            strength_arr = 0.14 + 0.83 * np.clip((strength_arr - p_lo) / (p_hi - p_lo), 0.0, 1.0)
        else:
            strength_arr = np.full_like(strength_arr, 0.5)
        # Keep at least some visual variety when a track is ultra-uniform.
        if float(np.std(strength_arr)) < 0.035:
            strength_arr = np.clip(strength_arr + 0.09 * np.sin(np.arange(len(strength_arr)) * np.pi / 2), 0.08, 0.985)

        points: list[BeatPoint] = []
        for t, s in zip(beat_times, strength_arr):
            is_down = bool(len(down_arr) and float(np.min(np.abs(down_arr - t))) < 0.055)
            points.append(BeatPoint(t=round(float(t), 4), strength=round(float(s), 4), downbeat=is_down))

        diffs = np.diff(beat_times)
        diffs = diffs[(diffs > 0.18) & (diffs < 2.5)]
        if len(diffs):
            bpm = float(60.0 / np.median(diffs))
        else:
            bpm = float(np.atleast_1d(librosa.feature.tempo(onset_envelope=onset, sr=SAMPLE_RATE, hop_length=HOP_LENGTH))[0])
        # Fold half/double-time estimates into a familiar 70–180 BPM window.
        while bpm < 70:
            bpm *= 2.0
        while bpm > 180:
            bpm /= 2.0

        peaks = self._downsample(onset_n, PREVIEW_PEAKS)
        strengths_sorted = np.sort(strength_arr)
        suggested = float(np.percentile(strengths_sorted, 38))
        suggested = round(float(np.clip(suggested, 0.22, 0.86)), 2)

        result = AnalysisResult(
            audio_id=audio_id,
            filename=filename,
            duration=round(duration, 3),
            sample_rate=SAMPLE_RATE,
            bpm=round(bpm, 2),
            beat_count=len(points),
            downbeat_count=sum(1 for p in points if p.downbeat),
            engine=engine,
            mode=mode,  # type: ignore[arg-type]
            peaks=[round(float(v), 4) for v in peaks],
            beats=points,
            suggested_threshold=suggested,
            analyzed_ms=int((time.perf_counter() - started) * 1000),
            warning=warning,
            **self.devices.result_meta,
            inference_ms=inference_ms,
        ).model_dump()
        with self._cache_lock:
            self._cache[key] = result
            try:
                target = self.settings.cache_dir / f"analysis_{audio_id}_{mode}.json"
                target.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            except Exception:
                pass
        return result

    def decode_audio(self, path: Path) -> np.ndarray:
        ffmpeg = shutil.which(self.settings.ffmpeg_bin) or self.settings.ffmpeg_bin
        cmd = [
            ffmpeg, "-v", "error", "-nostdin", "-i", str(path), "-vn", "-map", "0:a:0",
            "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "-acodec", "pcm_f32le", "pipe:1",
        ]
        try:
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=240, check=False)
        except FileNotFoundError as exc:
            raise AnalysisError("未找到 FFmpeg，请检查运行环境") from exc
        except subprocess.TimeoutExpired as exc:
            raise AnalysisError("音频解码超时，请尝试较短的音频") from exc
        if proc.returncode != 0:
            detail = proc.stderr.decode("utf-8", errors="replace").strip().splitlines()
            raise AnalysisError("音频解码失败：" + (detail[-1][:240] if detail else "未知格式错误"))
        signal = np.frombuffer(proc.stdout, dtype="<f4").astype(np.float32, copy=True)
        if signal.size == 0:
            raise AnalysisError("音频文件中没有可解码的音轨")
        return np.ascontiguousarray(signal)

    @staticmethod
    def _normalize(values: np.ndarray) -> np.ndarray:
        values = np.nan_to_num(np.asarray(values, dtype=np.float64), nan=0.0, posinf=0.0, neginf=0.0)
        if values.size == 0:
            return values
        values = np.maximum(values, 0.0)
        lo = float(np.percentile(values, 3))
        hi = float(np.percentile(values, 98.5))
        if hi - lo < 1e-9:
            return np.zeros_like(values)
        return np.clip((values - lo) / (hi - lo), 0.0, 1.0)

    @staticmethod
    def _downsample(values: np.ndarray, count: int) -> np.ndarray:
        if len(values) == 0:
            return np.zeros(count)
        if len(values) == 1:
            return np.full(count, float(values[0]))
        x_old = np.linspace(0.0, 1.0, len(values))
        x_new = np.linspace(0.0, 1.0, count)
        return np.interp(x_new, x_old, values)
