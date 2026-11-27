"""Red poslova (transkripcija, prevod, render).

JobQueue je interfejs; lokalno ThreadJobQueue (worker niti u istom procesu).
Za SaaS: RQ/Celery implementacija istog interfejsa, worker procesi na GPU
mašinama, stanje posla u Redis-u. API i frontend se ne menjaju (polling /jobs/<id>).
"""
from __future__ import annotations

import logging
import queue
import threading
import time
import traceback
import uuid
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

log = logging.getLogger("titlovi.jobs")


@dataclass
class Job:
    id: str
    kind: str
    workspace: str
    project_id: str | None
    status: str = "queued"          # queued | running | done | error | cancelled
    progress: float = 0.0
    message: str = "Na čekanju"
    result: Any = None
    error: str | None = None
    created: float = field(default_factory=time.time)
    finished: float | None = None

    def public(self) -> dict:
        d = asdict(self)
        d["progress"] = round(self.progress, 4)
        return d


class JobContext:
    """Ono što funkcija posla dobija: javljanje napretka i proveru otkazivanja."""

    def __init__(self, job: Job, cancel: threading.Event) -> None:
        self.job = job
        self.cancel = cancel

    def progress(self, fraction: float, message: str | None = None) -> None:
        self.job.progress = max(0.0, min(1.0, float(fraction)))
        if message:
            self.job.message = message

    def stage(self, lo: float, hi: float) -> Callable[[float, str], None]:
        """Napredak pod-koraka mapiran na opseg [lo, hi] ukupnog posla."""
        return lambda f, m=None: self.progress(lo + (hi - lo) * max(0.0, min(1.0, f)), m)


JobFn = Callable[[JobContext], Any]


class JobQueue(ABC):
    @abstractmethod
    def submit(self, kind: str, workspace: str, project_id: str | None, fn: JobFn) -> Job: ...

    @abstractmethod
    def get(self, job_id: str) -> Job | None: ...

    @abstractmethod
    def cancel(self, job_id: str) -> bool: ...

    @abstractmethod
    def active_for(self, workspace: str, project_id: str) -> list[Job]: ...


class ThreadJobQueue(JobQueue):
    def __init__(self, workers: int = 1) -> None:
        self._jobs: dict[str, Job] = {}
        self._cancel: dict[str, threading.Event] = {}
        self._q: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        for i in range(max(1, workers)):
            threading.Thread(target=self._worker, name=f"job-worker-{i}", daemon=True).start()

    def submit(self, kind, workspace, project_id, fn):
        job = Job(id=uuid.uuid4().hex[:12], kind=kind, workspace=workspace, project_id=project_id)
        with self._lock:
            self._jobs[job.id] = job
            self._cancel[job.id] = threading.Event()
            self._gc()
        self._q.put((job.id, fn))
        return job

    def get(self, job_id):
        return self._jobs.get(job_id)

    def cancel(self, job_id):
        ev = self._cancel.get(job_id)
        job = self._jobs.get(job_id)
        if not ev or not job or job.status in ("done", "error", "cancelled"):
            return False
        ev.set()
        if job.status == "queued":
            job.status, job.message, job.finished = "cancelled", "Otkazano", time.time()
        return True

    def active_for(self, workspace, project_id):
        return [j for j in self._jobs.values()
                if j.workspace == workspace and j.project_id == project_id and j.status in ("queued", "running")]

    def _gc(self) -> None:
        cutoff = time.time() - 6 * 3600
        for jid in [j.id for j in self._jobs.values() if j.finished and j.finished < cutoff]:
            self._jobs.pop(jid, None)
            self._cancel.pop(jid, None)

    def _worker(self) -> None:
        while True:
            job_id, fn = self._q.get()
            job = self._jobs.get(job_id)
            ev = self._cancel.get(job_id)
            if not job or job.status == "cancelled" or ev is None:
                continue
            job.status, job.message = "running", "Pokrećem…"
            try:
                job.result = fn(JobContext(job, ev))
                if ev.is_set():
                    job.status, job.message = "cancelled", "Otkazano"
                else:
                    job.status, job.progress, job.message = "done", 1.0, "Gotovo"
            except Exception as e:  # noqa: BLE001
                if ev.is_set() or type(e).__name__ == "Cancelled":
                    job.status, job.message = "cancelled", "Otkazano"
                else:
                    log.error("Posao %s (%s) pao:\n%s", job.id, job.kind, traceback.format_exc())
                    job.status, job.error, job.message = "error", str(e), "Greška"
            finally:
                job.finished = time.time()
