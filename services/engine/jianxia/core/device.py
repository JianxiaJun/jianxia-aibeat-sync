from __future__ import annotations

import logging
import threading
import time
from typing import Any

from .config import Settings

log = logging.getLogger("jianxia.device")

_DEVICE_ERROR_MARKERS = (
    "cuda", "cudnn", "cublas", "cufft", "cusolver", "curand", "nvrtc", "nvidia",
    "out of memory", "no kernel image", "device-side assert", "illegal memory access",
    "accelerated device", "gpu is not available", "torch not compiled with cuda",
)


class DeviceManager:
    """One shared inference device policy for every local model.

    ``auto`` (default) prefers a working CUDA device and falls back to CPU when the
    runtime, driver, GPU probe, model load, or a real inference call fails. Once a
    runtime fallback happens, subsequent jobs use CPU for the rest of this process.
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        self.requested = (settings.torch_device or "auto").strip().lower()
        self._lock = threading.RLock()
        self._resolved = False
        self._device = "cpu"
        self._device_name = "CPU"
        self._device_index: int | None = None
        self._torch_version: str | None = None
        self._cuda_runtime: str | None = None
        self._cuda_built = False
        self._cuda_available = False
        self._compute_capability: str | None = None
        self._arch_list: list[str] = []
        self._total_memory: int | None = None
        self._free_memory: int | None = None
        self._fallback_reason: str | None = None
        self._events: list[dict[str, Any]] = []
        self._probe_ms: float | None = None

    def resolve(self) -> "DeviceManager":
        with self._lock:
            if self._resolved:
                return self
            self._resolved = True
            try:
                import torch
                self._torch_version = torch.__version__
                self._cuda_runtime = torch.version.cuda
                self._cuda_built = bool(torch.version.cuda)
                self._cuda_available = bool(torch.cuda.is_available())
            except Exception as exc:  # noqa: BLE001
                self._fallback_reason = "无法导入 PyTorch，已使用 CPU：" + self._brief(exc)
                return self
            if self.requested == "cpu":
                self._fallback_reason = "JIANXIA_TORCH_DEVICE=cpu · 已强制使用 CPU"
                return self
            try:
                if not self._cuda_built:
                    raise RuntimeError("当前 PyTorch 是 CPU-only 构建")
                if not self._cuda_available:
                    raise RuntimeError("torch.cuda.is_available() 返回 False（未检测到可用 CUDA 显卡或驱动）")
                index = 0
                if self.requested not in {"auto", "cuda", "gpu"}:
                    if self.requested.startswith("cuda:"):
                        index = int(self.requested.split(":", 1)[1])
                    else:
                        raise RuntimeError(f"无法识别的设备策略 {self.requested!r}，可选 auto / cpu / cuda / cuda:N")
                if index < 0 or index >= torch.cuda.device_count():
                    raise RuntimeError(f"CUDA 设备编号 {index} 不存在")
                started = time.perf_counter()
                name = torch.cuda.get_device_name(index)
                capability = torch.cuda.get_device_capability(index)
                # A real kernel launch is stronger evidence than a driver enumeration:
                # catches missing DLLs, unsupported sm_* binaries and broken contexts.
                probe = torch.ones((32, 32), dtype=torch.float32, device=f"cuda:{index}")
                result = probe @ probe
                torch.cuda.synchronize(index)
                if not bool(torch.isfinite(result).all()):
                    raise RuntimeError("CUDA 探测运算产生了非有限值")
                del probe, result
                self._device = f"cuda:{index}"
                self._device_index = index
                self._device_name = str(name)
                self._compute_capability = f"{capability[0]}.{capability[1]}"
                self._arch_list = list(torch.cuda.get_arch_list())
                props = torch.cuda.get_device_properties(index)
                self._total_memory = int(props.total_memory)
                free, _total = torch.cuda.mem_get_info(index)
                self._free_memory = int(free)
                self._probe_ms = round((time.perf_counter() - started) * 1000, 1)
                self._events.append({"event": "cuda_ready", "component": "runtime", "detail": f"{name} · sm_{capability[0]}{capability[1]}", "at": time.time()})
                log.info("Inference device: %s · %s · sm_%s%s · CUDA %s · torch %s", self._device, name, capability[0], capability[1], self._cuda_runtime, self._torch_version)
            except Exception as exc:  # noqa: BLE001
                self._device = "cpu"
                self._fallback_reason = "GPU 不可用，已自动回退 CPU：" + self._brief(exc)
                self._events.append({"event": "startup_fallback", "component": "runtime", "detail": self._brief(exc), "at": time.time()})
                log.warning("%s", self._fallback_reason)
            return self

    @staticmethod
    def _brief(exc: BaseException, limit: int = 320) -> str:
        text = " ".join(str(exc).strip().split())
        return (text or exc.__class__.__name__)[:limit]

    @staticmethod
    def is_device_error(exc: BaseException) -> bool:
        name = exc.__class__.__name__.lower()
        if name in {"outofmemoryerror", "cudaerror", "acceleratorerror"}:
            return True
        text = str(exc).lower()
        return any(marker in text for marker in _DEVICE_ERROR_MARKERS)

    @property
    def device(self) -> str:
        self.resolve()
        return self._device

    @property
    def backend(self) -> str:
        return "cuda" if self.device.startswith("cuda") else "cpu"

    @property
    def is_cuda(self) -> bool:
        return self.backend == "cuda"

    @property
    def device_name(self) -> str:
        self.resolve()
        return self._device_name if self.is_cuda else "CPU"

    @property
    def fallback_reason(self) -> str | None:
        self.resolve()
        return self._fallback_reason

    @property
    def runtime_fallbacks(self) -> list[dict[str, Any]]:
        return [e for e in self._events if e.get("event") == "runtime_fallback"]

    def mark_runtime_fallback(self, component: str, exc: BaseException) -> bool:
        """Downgrade to CPU only for a real device-related failure while on CUDA."""
        with self._lock:
            if not self._device.startswith("cuda") or not self.is_device_error(exc):
                return False
            old = self._device
            reason = f"{component} GPU 推理失败（{old}），已自动回退 CPU 并重试：" + self._brief(exc)
            self._device = "cpu"
            self._fallback_reason = reason
            self._events.append({"event": "runtime_fallback", "component": component, "from": old, "detail": self._brief(exc), "at": time.time()})
            log.warning("%s", reason)
            return True

    def refresh_memory(self) -> None:
        if not self._cuda_available or self._device_index is None:
            return
        try:
            import torch
            free, total = torch.cuda.mem_get_info(self._device_index)
            self._free_memory = int(free)
            self._total_memory = int(total)
        except Exception:  # noqa: BLE001
            pass

    def describe(self) -> dict[str, Any]:
        self.resolve()
        self.refresh_memory()
        return {
            "requested": self.requested,
            "device": self.backend,
            "active_device": self._device,
            "device_name": self.device_name,
            "cuda_available": self._cuda_available,
            "cuda_runtime": self._cuda_runtime,
            "torch_version": self._torch_version,
            "compute_capability": self._compute_capability,
            "arch_list": list(self._arch_list),
            "vram_total_mb": round(self._total_memory / 1048576) if self._total_memory else None,
            "vram_free_mb": round(self._free_memory / 1048576) if self._free_memory is not None else None,
            "probe_ms": self._probe_ms,
            "fallback": bool(self.requested != "cpu" and not self.is_cuda),
            "fallback_reason": self._fallback_reason,
            "events": list(self._events),
        }

    @property
    def result_meta(self) -> dict[str, Any]:
        return {
            "device_used": self.backend,
            "device_name": self.device_name,
            "fallback_reason": (self._fallback_reason if self.requested != "cpu" else None),
        }
