"""Offline host-capability preflight for the Wan-Animate-2 adapter.

This reports observable local facts only. It never downloads weights, contacts a
model service, initializes a pipeline, or grants generation permission.
"""
from __future__ import annotations

import json
import os
import platform
import sys
from dataclasses import asdict, dataclass
from importlib import metadata, util
from pathlib import Path
from typing import Iterable

from .request import MODEL_IDS

DIFFUSERS_MINIMUM = "0.42.1"
PYTHON_MINIMUM = (3, 11)


@dataclass(frozen=True)
class HostCheck:
    name: str
    status: str
    detail: str
    observed: str | None = None
    required: str | None = None


@dataclass(frozen=True)
class HostPreflightReport:
    adapter_id: str
    status: str
    checks: tuple[HostCheck, ...]
    devices: tuple[str, ...]
    cached_models: tuple[str, ...]
    observation: str = "offline_current_host"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "adapter_id": self.adapter_id,
            "scope": "offline_host_capability_and_cache_inventory",
            "status": self.status,
            "checks": [asdict(check) for check in self.checks],
            "devices": list(self.devices),
            "cached_models": list(self.cached_models),
            "generation_ready": False,
            "state_modified": False,
            "network_access": False,
            "not_verified": [
                "checkpoint_component_pairing",
                "model_load_and_inference",
                "actual_vram_requirement",
                "video_decode_and_export",
                "render_quality",
            ],
        }


def _version(distribution: str) -> str | None:
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return None


def _cache_root() -> Path:
    home = os.environ.get("HF_HOME")
    if home:
        return Path(home).expanduser() / "hub"
    return Path.home() / ".cache" / "huggingface" / "hub"


def _cached_model_ids(cache_root: Path, model_ids: Iterable[str]) -> tuple[str, ...]:
    """Return model IDs whose standard HF hub cache contains a snapshot directory."""
    found: list[str] = []
    root = cache_root.expanduser()
    if not root.is_dir():
        return ()
    for model_id in model_ids:
        cache_name = "models--" + model_id.replace("/", "--")
        model_dir = root / cache_name
        snapshots = model_dir / "snapshots"
        try:
            if model_dir.is_dir() and any(
                child.is_dir() for child in snapshots.iterdir()
            ):
                found.append(model_id)
        except OSError:
            continue
    return tuple(found)


def _devices() -> tuple[str, ...]:
    """Inspect accelerator availability with a guarded, local Torch import."""
    devices = ["cpu"]
    if util.find_spec("torch") is None:
        return tuple(devices)
    try:
        import torch  # noqa: PLC0415 - deliberately optional and lazy
    except Exception:
        return tuple(devices)
    try:
        if torch.cuda.is_available():
            devices.append("cuda")
    except Exception:
        pass
    try:
        mps = getattr(getattr(torch, "backends", None), "mps", None)
        if mps is not None and mps.is_available():
            devices.append("mps")
    except Exception:
        pass
    return tuple(devices)


def inspect_host(
    *,
    cache_root: Path | None = None,
    python_version: str | None = None,
    diffusers_version: str | None = None,
    torch_version: str | None = None,
    devices: tuple[str, ...] | None = None,
) -> HostPreflightReport:
    """Create a deterministic report; optional observations are injection points."""
    checks: list[HostCheck] = []
    py = python_version or platform.python_version()
    try:
        py_tuple = tuple(int(part) for part in py.split(".")[:2])
    except (TypeError, ValueError):
        py_tuple = ()
    if py_tuple >= PYTHON_MINIMUM:
        checks.append(HostCheck("python", "passed", "Python meets the upstream minimum", py, ">=3.11"))
    else:
        checks.append(HostCheck("python", "blocked", "Python is below the upstream minimum", py, ">=3.11"))

    diffusers = diffusers_version if diffusers_version is not None else _version("diffusers")
    if diffusers is None:
        checks.append(HostCheck("diffusers", "needs_setup", "Diffusers distribution is not installed", required=f">={DIFFUSERS_MINIMUM}"))
    else:
        try:
            from packaging.version import Version  # noqa: PLC0415
            meets = Version(diffusers) >= Version(DIFFUSERS_MINIMUM)
        except Exception:
            meets = False
        checks.append(HostCheck("diffusers", "passed" if meets else "blocked",
                                "Diffusers meets security floor" if meets else "Diffusers is below the required security floor",
                                diffusers, f">={DIFFUSERS_MINIMUM}"))

    torch = torch_version if torch_version is not None else _version("torch")
    checks.append(HostCheck("torch", "passed" if torch else "needs_setup",
                            "Torch distribution is present" if torch else "Torch distribution is not installed",
                            torch, "upstream-compatible local build"))

    selected_devices = devices if devices is not None else _devices()
    checks.append(HostCheck("device_inventory", "passed" if selected_devices else "needs_validation",
                            "Locally detectable device inventory; CPU is the safe fallback",
                            ", ".join(selected_devices) if selected_devices else None))

    ids = tuple(MODEL_IDS.values())
    cached = _cached_model_ids(cache_root or _cache_root(), ids)
    checks.append(HostCheck("model_cache", "passed" if cached else "needs_setup",
                            "At least one registered model has a local HF snapshot" if cached else
                            "No registered model snapshot detected in the selected Hugging Face cache",
                            ", ".join(cached) if cached else None,
                            "local model snapshot; no download attempted"))

    statuses = {check.status for check in checks}
    status = "blocked" if "blocked" in statuses else "needs_setup" if "needs_setup" in statuses else "needs_validation"
    # Even an all-green inventory is not generation readiness: weights and runtime
    # behavior remain unverified until an explicitly consented hardware smoke render.
    return HostPreflightReport("wan_animate_2", status, tuple(checks), tuple(selected_devices), cached)


def main() -> int:
    report = inspect_host()
    print(json.dumps(report.to_dict(), indent=2))
    return 0 if report.status == "needs_validation" else 1


if __name__ == "__main__":
    raise SystemExit(main())
