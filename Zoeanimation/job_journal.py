"""Opt-in durable job records; inspection never resumes, deletes or republishes."""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import re
import stat
from itertools import islice
from time import monotonic_ns, time_ns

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
        started = monotonic_ns()
        record = {"schema_version": 1, "job_id": job_id, "status": "started",
                  "output": str(output), "staging": None, "artifact": None,
                  "started_unix_ns": time_ns()}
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
            record["elapsed_ns"] = monotonic_ns() - started
            record["status"] = "failed"
            _write(job, record)
            raise
        record["elapsed_ns"] = monotonic_ns() - started
        record["status"] = report["status"]
        if record["status"] == "completed":
            record["completed_unix_ns"] = time_ns()
        _write(job, record)
        return dict(report, job_id=job_id)


def inspect_job(journal_root: Path, job_id: str) -> dict:
    """Read a job only; a released lease does not prove descendants are gone."""
    job = _job_path(journal_root, job_id)
    result = {"job_id": job_id, "status": "needs_review", "output_matches_record": False,
              "staging_present": False, "staging_path": None, "output_path": None,
              "automatic_retry": False, "generation_ready": False}
    if job.is_symlink() or not job.is_dir():
        raise FileNotFoundError(job)
    info = job.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        return result
    try:
        fd = os.open(job / "lease", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return dict(result, status="uninitialised")
    with os.fdopen(fd, "rb") as lease:
        if not stat.S_ISREG(os.fstat(lease.fileno()).st_mode):
            return result
        try:
            fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return dict(result, status="active")
        try:
            fd = os.open(job / "record.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                    return result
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
            result["output_path"] = str(output.parent.resolve() / output.name)
            result["staging_present"] = bool(staging and staging.parent == output.parent
                and staging.name.startswith(".zoe-animation-") and not staging.is_symlink()
                and staging.is_dir())
            if result["staging_present"]:
                result["staging_path"] = str(staging.resolve())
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


def discover_recovery(journal_root: Path, output_root: Path, *, max_entries: int = 1000) -> dict:
    """Bounded, read-only restart discovery; unmatched staging is never safe to delete.

    Only immediate children of explicitly selected directories are examined.
    Active or damaged records may conceal associations; no process IDs are used.
    """
    _job_path(journal_root, "validation")
    if (not isinstance(output_root, Path) or not output_root.is_absolute()
            or output_root.is_symlink() or not output_root.is_dir()):
        raise ValueError("Expected absolute output directory")
    if type(max_entries) is not int or not 1 <= max_entries <= 10000:
        raise ValueError("Invalid discovery limit")

    def children(root):
        with os.scandir(root) as entries:
            paths = [Path(entry.path) for entry in islice(entries, max_entries + 1)]
        if len(paths) > max_entries:
            raise ValueError("Recovery discovery limit exceeded")
        return sorted(paths)

    jobs = []
    for path in children(journal_root):
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", path.name):
            continue
        if path.is_symlink() or not path.is_dir():
            continue
        try:
            jobs.append(inspect_job(journal_root, path.name))
        except (OSError, ValueError):
            jobs.append({"job_id": path.name, "status": "needs_review"})
    recorded = {job.get("staging_path") for job in jobs if job.get("staging_path")}
    staging = []
    for path in children(output_root):
        if not path.name.startswith(".zoe-animation-"):
            continue
        if path.is_symlink() or not path.is_dir():
            continue
        resolved = str(path.resolve())
        staging.append({"path": resolved, "association": "recorded" if resolved in recorded
                        else "not_matched_to_visible_record", "safe_to_delete": False})
    return {"scope": "read_only_restart_discovery", "jobs": jobs, "staging": staging,
            "active_or_uncertain_jobs": any(job["status"] in {"active", "needs_review", "uninitialised"}
                                            for job in jobs),
            "automatic_retry": False, "automatic_cleanup": False, "generation_ready": False}
