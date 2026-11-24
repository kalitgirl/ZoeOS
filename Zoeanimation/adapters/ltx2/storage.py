"""Local planning request snapshots; recovery never resumes inference."""
import json
import sqlite3
from dataclasses import asdict
from pathlib import Path

from .jobs import Job, JobController
from .request import AnimationRequest


class JobStore:
    def __init__(self, path: Path):
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, request TEXT NOT NULL, state TEXT NOT NULL)")

    def save(self, job: Job) -> None:
        if job.state not in ("queued", "blocked", "failed", "cancelled"):
            raise ValueError("Unsupported planning state")
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO jobs VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET request=excluded.request, state=excluded.state",
                       (job.id, json.dumps(asdict(job.request), allow_nan=False), job.state))

    def recover(self, controller: JobController) -> tuple[Job, ...]:
        """Explicitly requeue unfinished snapshots with fresh IDs for validation.

        Cancelled and failed snapshots are retained but not requeued.
        Repeated recovery creates new planning jobs; caller must invoke once
        per session. Original snapshots are not modified.
        """
        with sqlite3.connect(self.path) as db:
            rows = db.execute("SELECT request FROM jobs WHERE state IN ('queued', 'blocked') ORDER BY id").fetchall()
        requests = [AnimationRequest(**json.loads(row[0])) for row in rows]
        return tuple(controller.submit(request) for request in requests)
