from __future__ import annotations

import json
import shutil
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from ..core.config import Settings
from ..core.output_paths import job_output_missing


@dataclass
class Job:
    id: str
    kind: str
    status: str = "queued"
    progress: float = 0.0
    stage: str = "已加入队列"
    message: str = "等待本地引擎调度"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    result: dict[str, Any] | None = None
    error: str | None = None
    batch_id: str | None = None
    batch_name: str | None = None
    batch_index: int | None = None
    task_title: str | None = None

    def view(self) -> dict[str, Any]:
        return asdict(self)


class TaskCancelled(RuntimeError):
    """Raised by a worker when the operator cancels a running job."""


Reporter = Callable[[float, str, str], None]
Worker = Callable[[str, Reporter], dict[str, Any] | None]


class JobManager:
    """Single-worker local scheduler: heavy renders run one at a time to protect RAM."""

    def __init__(self, settings: Settings, max_workers: int = 1):
        self.settings = settings
        self._jobs: dict[str, Job] = {}
        self._cancel_events: dict[str, threading.Event] = {}
        self._lock = threading.RLock()
        self._max_workers = max_workers
        self._executor: ThreadPoolExecutor | None = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="jx-engine-job")
        self._load_recent()

    def _discard_work(self, job_id: str) -> None:
        work = self.settings.jobs_dir / job_id / "work"
        if work.is_dir():
            shutil.rmtree(work, ignore_errors=True)

    def _load_recent(self) -> None:
        if not self.settings.jobs_dir.exists():
            return
        files = sorted(self.settings.jobs_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        fields = Job.__dataclass_fields__
        for index, path in enumerate(files):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                interrupted = raw.get("status") in {"queued", "running"}
                if interrupted:
                    raw["status"] = "failed"
                    raw["stage"] = "已中断"
                    raw["error"] = "引擎在任务完成前退出，任务已中断"
                    raw["message"] = "上次运行被中断"
                    raw["updated_at"] = time.time()
                job = Job(**{key: raw[key] for key in fields if key in raw})
                if interrupted:
                    self._persist(job)
                    self._discard_work(job.id)
                if index < 30:
                    self._jobs[job.id] = job
            except Exception:
                continue

    def _persist(self, job: Job) -> None:
        try:
            self.settings.jobs_dir.mkdir(parents=True, exist_ok=True)
            path = self.settings.jobs_dir / f"{job.id}.json"
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(job.view(), ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(path)
        except Exception:
            # History persistence is best-effort; never fail a render because telemetry disk write failed.
            pass

    def submit(self, kind: str, worker: Worker, *, batch_id: str | None = None, batch_name: str | None = None, batch_index: int | None = None, task_title: str | None = None) -> Job:
        job = Job(id=f"job_{uuid.uuid4().hex[:12]}", kind=kind, batch_id=batch_id, batch_name=batch_name, batch_index=batch_index, task_title=task_title)
        with self._lock:
            self._jobs[job.id] = job
            self._cancel_events[job.id] = threading.Event()
            self._persist(job)
        with self._lock:
            if self._executor is None:
                self._executor = ThreadPoolExecutor(max_workers=self._max_workers, thread_name_prefix="jx-engine-job")
            executor = self._executor
        executor.submit(self._run, job.id, worker)
        return job

    def _run(self, job_id: str, worker: Worker) -> None:
        with self._lock:
            job = self._jobs[job_id]
            cancel_event = self._cancel_events.get(job_id)
            if job.status == "cancelled" or (cancel_event and cancel_event.is_set()):
                job.status = "cancelled"
                job.stage = "已取消"
                job.message = "任务在开始执行前已被取消"
                job.updated_at = time.time()
                self._persist(job)
                self._cancel_events.pop(job_id, None)
                return
            job.status = "running"
            job.progress = 1.0
            job.stage = "启动引擎"
            job.message = "本地工作进程已就绪"
            job.updated_at = time.time()
            self._persist(job)

        def report(progress: float, stage: str, message: str) -> None:
            with self._lock:
                current = self._jobs.get(job_id)
                if not current:
                    return
                current.progress = round(max(current.progress, min(100.0, float(progress))), 2)
                current.stage = stage
                current.message = message
                current.updated_at = time.time()
                self._persist(current)

        try:
            result = worker(job_id, report)
            report(100.0, "渲染完成", "卡点成片已生成")
            with self._lock:
                current = self._jobs[job_id]
                current.status = "succeeded"
                current.result = result or {}
                current.updated_at = time.time()
                self._persist(current)
        except TaskCancelled as exc:
            with self._lock:
                current = self._jobs[job_id]
                current.status = "cancelled"
                current.stage = "已取消"
                current.message = str(exc) or "任务已取消，临时文件已清理"
                current.error = None
                current.result = None
                current.updated_at = time.time()
                self._persist(current)
                self._cancel_events.pop(job_id, None)
        except Exception as exc:  # noqa: BLE001
            with self._lock:
                current = self._jobs[job_id]
                current.status = "failed"
                current.error = str(exc)[:1500] or exc.__class__.__name__
                current.stage = "渲染失败"
                current.message = current.error
                current.updated_at = time.time()
                self._persist(current)
                detail = self.settings.jobs_dir / f"{job_id}.error.log"
                try:
                    detail.write_text(traceback.format_exc(), encoding="utf-8")
                except Exception:
                    pass
                self._cancel_events.pop(job_id, None)
            return
        with self._lock:
            self._cancel_events.pop(job_id, None)

    def request_cancel(self, job_id: str) -> dict[str, Any] | None:
        """Request cooperative cancellation. The renderer kills FFmpeg and removes partial output."""
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job.status not in {"queued", "running"}:
                return None
            event = self._cancel_events.setdefault(job_id, threading.Event())
            event.set()
            if job.status == "queued":
                job.status = "cancelled"
                job.stage = "已取消"
                job.message = "排队任务已取消，未开始处理"
                job.error = None
            else:
                job.message = "正在取消任务，等待渲染进程退出…"
            job.updated_at = time.time()
            self._persist(job)
            return job.view()

    def is_cancel_requested(self, job_id: str) -> bool:
        event = self._cancel_events.get(job_id)
        return bool(event and event.is_set())

    def _public_view(self, job: Job) -> dict[str, Any]:
        view = job.view()
        view["output_missing"] = job_output_missing(self.settings, view)
        return view

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return self._public_view(job) if job else None

    def recent(self, limit: int = 12) -> list[dict[str, Any]]:
        with self._lock:
            return [self._public_view(j) for j in sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)[:limit]]

    def active(self) -> list[dict[str, Any]]:
        """All unfinished tasks in scheduler order; queued items include a 1-based position."""
        with self._lock:
            running = sorted((j for j in self._jobs.values() if j.status == "running"), key=lambda j: j.created_at)
            queued = sorted((j for j in self._jobs.values() if j.status == "queued"), key=lambda j: j.created_at)
            rows: list[dict[str, Any]] = []
            for job in running:
                view = self._public_view(job); view["queue_position"] = 0; rows.append(view)
            for position, job in enumerate(queued, start=1):
                view = self._public_view(job); view["queue_position"] = position; rows.append(view)
            return rows

    def delete_many(self, job_ids: list[str]) -> dict[str, list[str]]:
        """Remove terminal history records and their job metadata.

        Rendered output files under data/outputs are intentionally preserved. Active jobs
        are skipped so a render in progress can never lose its scheduler entry.
        """
        deleted: list[str] = []
        skipped: list[str] = []
        with self._lock:
            for job_id in dict.fromkeys(job_ids):
                job = self._jobs.get(job_id)
                if not job or job.status in {"queued", "running"}:
                    skipped.append(job_id)
                    continue
                self._jobs.pop(job_id, None)
                self._cancel_events.pop(job_id, None)
                deleted.append(job_id)
                for suffix in (".json", ".tmp", ".error.log"):
                    try:
                        (self.settings.jobs_dir / f"{job_id}{suffix}").unlink(missing_ok=True)
                    except OSError:
                        pass
                try:
                    (self.settings.data_dir / "render_payloads" / f"{job_id}.json").unlink(missing_ok=True)
                    (self.settings.data_dir / "template_payloads" / f"{job_id}.json").unlink(missing_ok=True)
                    for folder in ("vocal_payloads", "audio_payloads", "scene_payloads", "reframe_payloads"):
                        (self.settings.data_dir / folder / f"{job_id}.json").unlink(missing_ok=True)
                except OSError:
                    pass
        return {"deleted": deleted, "skipped": skipped}

    def shutdown(self) -> None:
        for event in list(self._cancel_events.values()):
            event.set()
        with self._lock:
            executor = self._executor
            self._executor = None
        if executor is not None:
            executor.shutdown(wait=False, cancel_futures=True)
