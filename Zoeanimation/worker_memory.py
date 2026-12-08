"""Memory accounting for a fresh, dedicated animation child only.

CUDA counters are process/device allocator statistics, not total GPU memory.
Never call this probe in a shared inference process.
"""
from __future__ import annotations

from .execution_telemetry import _process_rss_high_water_bytes


def _count(value):
    return value if type(value) is int and value >= 0 else None


class WorkerMemory:
    def __init__(self, backend, torch=None):
        self.backend = backend
        self.torch = torch
        self.device = None
        self.reset = False
        self.baseline = None
        self.error = None
        if backend == "cuda":
            try:
                if torch is None or not torch.cuda.is_available():
                    raise RuntimeError("CUDA unavailable")
                self.device = torch.cuda.current_device()
                torch.cuda.synchronize(self.device)
                self.baseline = _count(torch.cuda.memory_allocated(self.device))
                torch.cuda.reset_peak_memory_stats(self.device)
                self.reset = True
            except Exception:
                self.error = "allocator_setup_failed"

    def finish(self):
        allocated = reserved = None
        synchronized = False
        if self.reset:
            try:
                cuda = self.torch.cuda
                if cuda.current_device() != self.device:
                    raise RuntimeError("Device changed")
                cuda.synchronize(self.device)
                synchronized = True
                allocated = _count(cuda.max_memory_allocated(self.device))
                reserved = _count(cuda.max_memory_reserved(self.device))
                if allocated is None or reserved is None or reserved < allocated:
                    raise ValueError("Invalid allocator statistics")
            except Exception:
                self.error = "allocator_read_failed"
                allocated = reserved = None
        return {
            "scope": "dedicated_worker_memory",
            "backend_requested": self.backend,
            "worker_process_lifetime_peak_rss_bytes": _process_rss_high_water_bytes(),
            "ram_scope": "worker_process_only_includes_imports_excludes_descendants",
            "cuda_device_index": self.device,
            "cuda_baseline_allocated_bytes": self.baseline,
            "cuda_peak_allocated_bytes": allocated,
            "cuda_peak_reserved_bytes": reserved,
            "cuda_peak_scope": "selected_device_torch_allocator_since_reset",
            "allocator_peak_counters_reset": self.reset,
            "end_device_synchronized": synchronized,
            "measurement_error": self.error,
            "generation_ready": False,
        }
