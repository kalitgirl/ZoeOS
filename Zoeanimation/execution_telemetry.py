"""Post-validation local artifact telemetry, not model performance attestation."""
from __future__ import annotations

import hashlib
import os
import stat
import sys
from pathlib import Path
from time import perf_counter_ns


def _process_rss_high_water_bytes() -> int | None:
    # Unix process lifetime high-water mark, not peak RAM of this render.
    try:
        import resource
        value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if type(value) is not int or value <= 0:
            return None
        if sys.platform == "darwin":
            return value
        if sys.platform.startswith("linux"):
            return value * 1024
    except (ImportError, OSError, ValueError):
        pass
    return None


def completed_artifact_telemetry(path: Path, started_ns: int, *, backend: str) -> dict:
    """Call after a successful executor and artifact validator; never launches a model."""
    if type(started_ns) is not int or started_ns < 0:
        raise ValueError("Invalid monotonic start time")
    elapsed = perf_counter_ns() - started_ns
    if elapsed <= 0:
        raise ValueError("Invalid elapsed execution time")
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size <= 0:
            raise ValueError("Expected a nonempty regular output file")
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        after = os.fstat(stream.fileno())
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
            after.st_size, after.st_mtime_ns, after.st_ctime_ns
        ):
            raise ValueError("Output changed while hashing")
    return {
        "scope": "executor_wall_time_and_artifact",
        "backend_requested": backend,
        "elapsed_seconds": elapsed / 1e9,
        "artifact_sha256": digest.hexdigest(),
        "artifact_bytes": before.st_size,
        "process_lifetime_peak_rss_bytes": _process_rss_high_water_bytes(),
        "peak_ram_bytes": None,
        "peak_vram_bytes": None,
        "timing_includes": "executor_setup_loading_inference_export_validation",
        "provenance_verified": False,
        "quality_verified": False,
        "generation_ready": False,
    }
