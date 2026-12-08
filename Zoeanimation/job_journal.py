"""Opt-in durable job records; inspection never resumes, deletes or republishes."""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import re

from .isolated_worker import run_isolated
from .worker_publication import verify_staged_artifact


def _job_path(root: Path, job_id: str) -> Path:
    if not isinstance(root, Path) or not root.is_absolute() or root.is_symlink():
        raise ValueError("Expected an absolute private journal directory")
    info = root.stat()
    if not root.is_dir() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Journal directory must be private and user-owned")
    if not isinstance(job_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", job_id):
        raise ValueError("Invalid job ID")
    return root / job_id


def _sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write(job, record):
    temporary = job / "record.tmp"
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(record, stream, allow_nan=False, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, job / "record.json")
    _sync_dir(job)


def run_recoverable(request, output: Path, *, journal_root: Path, job_id: str, **kwargs):
    """Reserve a job ID once; record publication intent before linking output."""
    if not isinstance(output, Path) or not output.is_absolute():
        raise ValueError("Expected absolute output path")
    job = _job_path(journal_root, job_id)
    job.mkdir(mode=0o700)  # No duplicate execution for an existing ID.
    _sync_dir(journal_root)
    with (job / "lease").open("xb") as lease:
        fcntl.flock(lease, fcntl.LOCK_EX)
        record = {"schema_version": 1, "job_id": job_id, "status": "started",
                  "output": str(output), "staging": None, "artifact": None}
        _write(job, record)

        def event(kind, work, telemetry):
            if kind == "staging":
                record.update(status="running", staging=str(work))
            elif kind == "prepared":
                record.update(status="prepared", artifact={k: telemetry[k] for k in (
                    "scope", "generation_ready", "artifact_bytes", "artifact_sha256")})
            else:
                raise ValueError("Unexpected journal event")
            _write(job, record)

        try:
            report = run_isolated(request, output, _journal_event=event, **kwargs)
        except Exception:
            record["status"] = "failed"
            _write(job, record)
            raise
        record["status"] = report["status"]
        _write(job, record)
        return dict(report, job_id=job_id)


def inspect_job(journal_root: Path, job_id: str) -> dict:
    """Read a job only; a released lease does not prove descendants are gone."""
    job = _job_path(journal_root, job_id)
    result = {"job_id": job_id, "status": "needs_review", "output_matches_record": False,
              "staging_present": False, "automatic_retry": False, "generation_ready": False}
    if job.is_symlink() or not job.is_dir():
        raise FileNotFoundError(job)
    try:
        fd = os.open(job / "lease", os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return dict(result, status="uninitialised")
    with os.fdopen(fd, "rb") as lease:
        try:
            fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return dict(result, status="active")
        try:
            fd = os.open(job / "record.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                raw = stream.read(65537)
            if len(raw) > 65536:
                return result
            record = json.loads(raw)
            if (not isinstance(record, dict) or record.get("schema_version") != 1
                    or record.get("job_id") != job_id):
                return result
            output = Path(record["output"])
            staging = Path(record["staging"]) if record.get("staging") else None
            if not output.is_absolute():
                return result
            result["staging_present"] = bool(staging and staging.parent == output.parent
                and staging.name.startswith(".zoe-animation-") and staging.exists())
            if record.get("artifact") is not None:
                try:
                    verify_staged_artifact(output, record["artifact"])
                    result["output_matches_record"] = True
                except (OSError, ValueError):
                    pass
            state = record.get("status")
            if state == "completed":
                result["status"] = "completed" if result["output_matches_record"] else "output_unverified"
            elif state in ("cancelled", "timed_out", "failed") and not result["output_matches_record"]:
                result["status"] = state
            elif result["output_matches_record"]:
                result["status"] = "publication_uncertain"
            elif state in ("started", "running", "prepared"):
                result["status"] = "interrupted"
            return result
        except (OSError, ValueError, TypeError, KeyError):
            return result
