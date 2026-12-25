from __future__ import annotations

import dataclasses
import os
import pathlib
import time
import uuid
from unittest.mock import patch

import pytest

from jianxia.assets import AssetStore
from jianxia.audio.beat_analyzer import BeatAnalyzer
from jianxia.audio.vocal_separator import VocalSeparator
from jianxia.core.config import settings
from jianxia.core.device import DeviceManager
from jianxia.schemas.features import VocalSeparateRequest

RUN_GPU = os.environ.get("JX_RUN_GPU_TESTS") == "1"


def gpu_available() -> bool:
    try:
        import torch
        return bool(torch.cuda.is_available() and torch.version.cuda)
    except Exception:
        return False


def test_default_policy_is_auto_and_probe_reports_real_runtime():
    assert settings.torch_device == "auto"
    manager = DeviceManager(settings).resolve()
    info = manager.describe()
    assert info["requested"] == "auto"
    assert info["torch_version"]
    if gpu_available():
        assert info["device"] == "cuda" and manager.is_cuda
        assert info["cuda_runtime"] and info["device_name"] and "NVIDIA" in info["device_name"]
        assert info["compute_capability"] and info["arch_list"] and "sm_120" in info["arch_list"]
        assert info["fallback"] is False and info["probe_ms"] is not None
        assert info["vram_total_mb"] and info["vram_free_mb"] > 0
    else:
        assert info["device"] == "cpu" and info["fallback"] is True and info["fallback_reason"]


def test_unavailable_gpu_and_forced_cpu_fall_back_cleanly():
    bad = DeviceManager(dataclasses.replace(settings, torch_device="cuda:99")).resolve()
    assert bad.backend == "cpu" and bad.describe()["fallback"] is True
    assert bad.fallback_reason and "回退 CPU" in bad.fallback_reason
    forced = DeviceManager(dataclasses.replace(settings, torch_device="cpu")).resolve()
    assert forced.backend == "cpu" and forced.describe()["fallback"] is False
    assert "强制使用 CPU" in (forced.fallback_reason or "")


def test_only_device_errors_trigger_runtime_downgrade():
    manager = DeviceManager(settings).resolve()
    if not manager.is_cuda:
        pytest.skip("CUDA runtime not available for runtime downgrade check")
    assert manager.mark_runtime_fallback("unit", ValueError("bad tensor shape")) is False
    assert manager.is_cuda
    assert manager.mark_runtime_fallback("unit", RuntimeError("CUDA out of memory. Tried to allocate 2 GiB")) is True
    assert manager.backend == "cpu"
    assert manager.describe()["fallback"] is True
    assert any(e["event"] == "runtime_fallback" and e["component"] == "unit" for e in manager.describe()["events"])


@pytest.mark.skipif(not RUN_GPU or not gpu_available(), reason="set JX_RUN_GPU_TESTS=1 on an NVIDIA CUDA machine")
def test_beat_this_runs_on_cuda_after_warmup():
    analyzer = BeatAnalyzer(dataclasses.replace(settings, torch_device="auto"))
    assert analyzer.warmup() is True
    assert analyzer.model_device.startswith("cuda:")
    audio = pathlib.Path(settings.data_dir) / "demo" / "落日之后-示例音轨.wav"
    key = "pytest_beat_gpu_" + uuid.uuid4().hex[:8]
    result = analyzer.analyze(key, audio, "demo.wav", "strong")
    cache = settings.cache_dir / f"analysis_{key}_strong.json"
    cache.unlink(missing_ok=True)
    assert result["device_used"] == "cuda" and result["fallback_reason"] is None
    assert result["inference_ms"] is not None and result["beat_count"] == 52
    assert analyzer.warmup_ms is not None


@pytest.mark.skipif(not RUN_GPU or not gpu_available(), reason="set JX_RUN_GPU_TESTS=1 on an NVIDIA CUDA machine")
def test_beat_this_injected_cuda_oom_retries_cpu_and_completes():
    analyzer = BeatAnalyzer(dataclasses.replace(settings, torch_device="auto"))
    assert analyzer.warmup() is True and analyzer.model_device.startswith("cuda:")

    class ExplodingCudaModel:
        def __call__(self, *args, **kwargs):
            raise RuntimeError("CUDA out of memory. Tried to allocate 4 GiB")

    analyzer.model = ExplodingCudaModel()
    key = "pytest_beat_oom_" + uuid.uuid4().hex[:8]
    audio = pathlib.Path(settings.data_dir) / "demo" / "落日之后-示例音轨.wav"
    result = analyzer.analyze(key, audio, "demo.wav", "strong")
    (settings.cache_dir / f"analysis_{key}_strong.json").unlink(missing_ok=True)
    assert result["engine"] == "beat_this-final0" and result["beat_count"] == 52
    assert result["device_used"] == "cpu" and analyzer.model_device == "cpu"
    assert "Beat This GPU 推理失败" in result["fallback_reason"] and "CPU" in result["warning"]


@pytest.mark.skipif(not RUN_GPU or not gpu_available(), reason="set JX_RUN_GPU_TESTS=1 on an NVIDIA CUDA machine")
def test_demucs_injected_cuda_oom_retries_cpu_and_writes_stems():
    store = AssetStore(settings)
    separator = VocalSeparator(settings, store, DeviceManager(settings).resolve())
    import demucs.apply as demucs_apply
    original = demucs_apply.apply_model
    seen: list[str] = []

    def flaky(model, *args, **kwargs):
        device = str(kwargs.get("device", ""))
        seen.append(device)
        if device.startswith("cuda"):
            raise RuntimeError("CUDA out of memory. Tried to allocate 2 GiB")
        return original(model, *args, **kwargs)

    job_id = "job_pytest_demucs_oom_" + uuid.uuid4().hex[:6]
    out_dir = settings.outputs_dir / "vocal" / job_id
    try:
        with patch("demucs.apply.apply_model", side_effect=flaky):
            result = separator.separate(job_id, lambda *_: None, VocalSeparateRequest(audio_id="demo_luori_track", split_seconds=0))
        assert result["engine"] == "demucs-htdemucs" and result["device_used"] == "cpu"
        assert "Demucs GPU 推理失败" in result["fallback_reason"] and seen[0].startswith("cuda") and seen[-1] == "cpu"
        assert result["vocals"]["size"] > 1_000_000 and result["accompaniment"]["size"] > 1_000_000
        assert result["inference_ms"] and result["inference_ms"] > 0
    finally:
        import shutil
        shutil.rmtree(out_dir, ignore_errors=True)
