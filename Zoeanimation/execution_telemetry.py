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


def _current_rss_bytes() -> int | None:
    try:
        import psutil
        value = psutil.Process().memory_info().rss
        return value if type(value) is int and value >= 0 else None
    except Exception:
        return None


class StageTelemetry:
    """Boundary samples only; never resets global allocator counters.

    Optional synchronization measures host wall time including device completion,
    not kernel-only time. Shared processes remain unsynchronized by default.
    RSS and allocator samples can miss temporary allocations between marks.
    """
    def __init__(self, torch, backend: str, *, synchronize_accelerator: bool = False):
        if type(synchronize_accelerator) is not bool:
            raise ValueError("synchronize_accelerator must be boolean")
        self._sync = synchronize_accelerator and backend in {"cuda", "mps"}
        self.torch = torch
        self.backend = backend
        self.stages = {}
        self.samples = []
        self._device = None
        if backend == "cuda":
            try:
                self._device = torch.cuda.current_device()
            except Exception:
                pass
        self._synchronize()
        self._last_ns = perf_counter_ns()
        self._sample("start")
        if self._sync:
            self._last_ns = perf_counter_ns()

    def _synchronize(self):
        if not self._sync:
            return
        if self.backend == "cuda":
            if self._device is None or self.torch.cuda.current_device() != self._device:
                raise RuntimeError("Cannot synchronize: selected CUDA device changed or unknown")
            self.torch.cuda.synchronize(self._device)
        else:
            self.torch.mps.synchronize()

    def _sample(self, label: str):
        allocated = None
        try:
            if self.backend == "cuda" and self._device is not None:
                allocated = self.torch.cuda.memory_allocated(self._device)
            elif self.backend == "mps":
                allocated = self.torch.mps.current_allocated_memory()
        except Exception:
            pass
        self.samples.append({
            "boundary": label,
            "rss_bytes": _current_rss_bytes(),
            "torch_allocated_bytes": allocated if type(allocated) is int and allocated >= 0 else None,
        })

    def mark(self, stage: str):
        if stage in self.stages:
            raise ValueError("Duplicate stage")
        self._synchronize()
        now = perf_counter_ns()
        if now < self._last_ns:
            raise ValueError("Monotonic clock moved backwards")
        self.stages[stage] = (now - self._last_ns) / 1e9
        self._sample(stage)
        self._last_ns = perf_counter_ns()

    def report(self) -> dict:
        def largest(field):
            return max((s[field] for s in self.samples if s[field] is not None), default=None)
        return {
            "stage_host_wall_seconds": dict(self.stages),
            "memory_boundary_samples": [dict(s) for s in self.samples],
            "max_sampled_rss_bytes": largest("rss_bytes"),
            "max_sampled_torch_allocated_bytes": largest("torch_allocated_bytes"),
            "cuda_device_index": self._device,
            "accelerator_synchronized": self._sync,
            "stage_timing_scope": ("device_synchronized_host_wall" if self._sync else "host_wall"),
            "kernel_only_timing": False,
            "memory_scope": "boundary_samples_not_generation_peaks",
            "allocator_peak_counters_reset": False,
        }
