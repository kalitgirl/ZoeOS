"""In-memory planning job lifecycle; deliberately cannot start model execution."""
from dataclasses import dataclass, replace
from uuid import uuid4
from typing import Callable
from datetime import datetime, timezone
from .request import AnimationRequest
from .planning import plan, RenderPlan


@dataclass(frozen=True)
class Job:
    id: str
    request: AnimationRequest
    state: str = "queued"
    render_plan: RenderPlan | None = None
    error: str | None = None


@dataclass(frozen=True)
class JobEvent:
    sequence: int
    job_id: str
    state: str
    timestamp: str
    planning_percent: int | None
    rendering_percent: int | None = None
    eta_seconds: float | None = None
    schema_version: int = 1


class JobController:
    """Single-threaded planning controller. Optional snapshot writer; no worker or inference."""
    def __init__(self, save: Callable[[Job], None] | None = None):
        self._jobs: dict[str, Job] = {}
        self._save = save
        self._events: list[JobEvent] = []
        self._sequence = 0

    def _commit(self, job: Job) -> Job:
        if self._save is not None:
            self._save(job)
        self._jobs[job.id] = job
        self._sequence += 1
        self._events.append(JobEvent(
            self._sequence, job.id, job.state,
            datetime.now(timezone.utc).isoformat(),
            {"queued": 0, "blocked": 100}.get(job.state)))
        return job

    def drain_events(self) -> tuple[tuple[str, str], ...]:
        return tuple((event.job_id, event.state) for event in self.drain_structured_events())

    def drain_structured_events(self) -> tuple[JobEvent, ...]:
        events = tuple(self._events)
        self._events.clear()
        return events

    def submit(self, request: AnimationRequest) -> Job:
        job = Job(uuid4().hex, request)
        return self._commit(job)

    def restore(self, job_id: str, request: AnimationRequest) -> Job:
        """Restore a planning snapshot without replacing a live job."""
        if job_id in self._jobs:
            existing = self._jobs[job_id]
            if existing.request != request:
                raise ValueError("Conflicting persistent job ID")
            return existing
        job = Job(job_id, request)
        self._jobs[job_id] = job
        return job

    def get(self, job_id: str) -> Job:
        return self._jobs[job_id]

    def prepare(self, job_id: str, *, max_output_bytes: int = 512 * 1024**2) -> Job:
        job = self.get(job_id)
        if job.state != "queued":
            raise ValueError("Only queued jobs can be prepared")
        try:
            result = plan(job.request, max_output_bytes=max_output_bytes)
        except ValueError as exc:
            updated = replace(job, state="failed", error=str(exc))
        else:
            updated = replace(job, state="blocked", render_plan=result,
                              error="Model execution is disabled")
        return self._commit(updated)

    def cancel(self, job_id: str) -> Job:
        job = self.get(job_id)
        if job.state == "cancelled":
            return job
        if job.state not in ("queued", "blocked"):
            raise ValueError("Job cannot be cancelled in its current state")
        updated = replace(job, state="cancelled")
        return self._commit(updated)

    def retry(self, job_id: str) -> Job:
        job = self.get(job_id)
        if job.state != "failed":
            raise ValueError("Only failed planning jobs can be retried")
        return self.submit(job.request)
