"""In-memory background-job registry (story 3.1).

Tracks long-running scans and cleanups so the UI can poll status + progress. Thread-safe
(jobs run in worker threads). Deliberately behind a small interface so it can move to a
durable/queued backend later (Epic 9) without touching the routes.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

JobStatus = Literal["queued", "running", "done", "error"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Job:
    id: str
    user: str
    type: str                       # "scan" | "cleanup"
    status: JobStatus = "queued"
    done: int = 0
    total: int = 0
    result: Any = None
    error: str | None = None
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)

    @property
    def progress(self) -> float:
        """Percent complete (0-100)."""
        return round(100.0 * self.done / self.total, 1) if self.total else 0.0


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def create(self, user: str, type: str) -> Job:
        job = Job(id=uuid.uuid4().hex, user=user, type=type)
        with self._lock:
            self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def active_for(self, user: str, type: str) -> Job | None:
        """Return a queued/running job of *type* for *user*, if any."""
        with self._lock:
            for j in self._jobs.values():
                if j.user == user and j.type == type and j.status in ("queued", "running"):
                    return j
        return None

    def _update(self, job_id: str, **changes) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            for k, v in changes.items():
                setattr(job, k, v)
            job.updated_at = _now()

    def mark_running(self, job_id: str) -> None:
        self._update(job_id, status="running")

    def set_progress(self, job_id: str, done: int, total: int) -> None:
        self._update(job_id, done=done, total=total)

    def set_done(self, job_id: str, result: Any) -> None:
        job = self.get(job_id)
        total = job.total if job else 0
        self._update(job_id, status="done", result=result, done=total or (job.done if job else 0))

    def set_error(self, job_id: str, message: str) -> None:
        self._update(job_id, status="error", error=message)
