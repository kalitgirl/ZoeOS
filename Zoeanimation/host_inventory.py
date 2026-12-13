"""Local resource observations, not execution permission.

No downloads, model loads, subprocesses or dependency installs. CUDA probing
is opt-in because Torch may initialize a device context. Precision support
is deliberately unknown until the selected runtime validates it.
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from .resource_budget import Inventory


@dataclass(frozen=True)
class HostInventoryReport:
    inventory: Inventory
    storage_root: str
    device_index: int | None
    observations: tuple[str, ...]


def _bytes(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _available_ram() -> int | None:
    # Optional cross-platform dependency; never install it here.
    try:
        import psutil
        return _bytes(psutil.virtual_memory().available)
    except Exception:
        pass
    try:
        with Path("/proc/meminfo").open(encoding="ascii") as stream:
            for line in stream:
                fields = line.split()
                if len(fields) == 3 and fields[0] == "MemAvailable:" and fields[2] == "kB":
                    count = _bytes(int(fields[1]))
                    return None if count is None else count * 1024
    except (OSError, ValueError):
        pass
    return None


def _cuda_memory(device_index: int) -> tuple[str | None, int | None]:
    try:
        import torch
        if not torch.cuda.is_available() or device_index >= torch.cuda.device_count():
            return None, None
        backend = "rocm" if getattr(torch.version, "hip", None) else "cuda"
        free, total = torch.cuda.mem_get_info(device_index)
        free, total = _bytes(free), _bytes(total)
        if free is None or total is None or free > total:
            return backend, None
        return backend, free
    except Exception:
        return None, None


def _mps_backend() -> str | None:
    try:
        import torch
        mps = getattr(torch.backends, "mps", None)
        return "mps" if mps is not None and mps.is_available() else None
    except Exception:
        return None


def inspect_local_inventory(
    storage_root: Path,
    *,
    backend: str = "cpu",
    device_index: int = 0,
    probe_accelerator: bool = False,
) -> HostInventoryReport:
    """Inspect the selected host and existing storage volume.

    Storage is one volume only; callers must not combine budgets for different
    volumes. RAM and VRAM are transient observations, not reservations.
    Unified-memory MPS and unprobed GPU precision stay unknown.
    """
    if backend not in {"cpu", "cuda", "rocm", "mps"}:
        raise ValueError("Unsupported backend selection")
    if type(device_index) is not int or device_index < 0:
        raise ValueError("Device index must be a nonnegative integer")
    if type(probe_accelerator) is not bool:
        raise ValueError("probe_accelerator must be boolean")

    notes: list[str] = []
    root = Path(storage_root).expanduser()
    try:
        root = root.resolve(strict=True)
        storage = _bytes(shutil.disk_usage(root).free) if root.is_dir() else None
    except (OSError, RuntimeError, ValueError):
        storage = None
    if storage is None:
        notes.append("storage_volume_unverified")

    ram = _available_ram()
    if ram is None:
        notes.append("available_ram_unknown")

    observed_backend = "cpu" if backend == "cpu" else None
    vram = None
    selected_index = device_index if backend in {"cuda", "rocm"} else None
    if selected_index is not None and probe_accelerator:
        observed_backend, vram = _cuda_memory(device_index)
    elif backend == "mps" and probe_accelerator:
        observed_backend = _mps_backend()
    elif backend != "cpu":
        notes.append("accelerator_not_probed")
    if observed_backend is None:
        notes.append("backend_unknown")
    if backend != "cpu" and vram is None:
        notes.append("free_vram_unknown")
    notes.append("precision_requires_runtime_validation")
    notes.append("single_storage_volume_only")
    notes.append("transient_memory_not_reserved")

    return HostInventoryReport(
        Inventory(observed_backend, None, vram, ram, storage),
        str(root), selected_index, tuple(notes),
    )
