"""Read-only host readiness diagnostics for the opt-in Wan-Animate-2 smoke render.

No checkpoints are loaded, no files are downloaded, and no model is executed.
A successful observation is NOT proof of generation or quality readiness.
"""
from __future__ import annotations

import argparse
import importlib
from importlib import metadata
import json
import os
from pathlib import Path
import re
import shutil
from typing import Any

from .request import MODEL_IDS


def _installed_version(distribution: str) -> str | None:
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return None


def _at_least(version: str, minimum: tuple[int, int, int]) -> bool | None:
    match = re.match(r"^(\d+)\.(\d+)\.(\d+)(?!\d)", version)
    if not match:
        return None
    return tuple(int(x) for x in match.groups()) >= minimum


def _default_cache_root() -> Path:
    if os.environ.get("HF_HUB_CACHE"):
        return Path(os.environ["HF_HUB_CACHE"]).expanduser()
    if os.environ.get("HF_HOME"):
        return Path(os.environ["HF_HOME"]).expanduser() / "hub"
    if os.environ.get("XDG_CACHE_HOME"):
        return Path(os.environ["XDG_CACHE_HOME"]).expanduser() / "huggingface" / "hub"
    return Path.home() / ".cache" / "huggingface" / "hub"


def _check_model_cache(model_id: str, root: Path) -> dict[str, Any]:
    """Detect plausible local snapshots, without claiming weight completeness."""
    storage = root / ("models--" + model_id.replace("/", "--"))
    snapshots = storage / "snapshots"
    if not snapshots.is_dir():
        return {"status": "blocked", "detail": "No local Hugging Face snapshot directory"}
    candidates = []
    for snapshot in sorted(snapshots.iterdir()):
        if not snapshot.is_dir():
            continue
        manifests = [snapshot / "modular_model_index.json", snapshot / "model_index.json"]
        manifest = next((p for p in manifests if p.is_file()), None)
        if manifest is None:
            continue
        # No model bytes are read; this is an inventory, not a completeness check.
        weights = [p for p in snapshot.rglob("*.safetensors") if p.is_file()]
        if weights:
            candidates.append({
                "snapshot": str(snapshot),
                "manifest": manifest.name,
                "weight_files_observed": len(weights),
            })
    if not candidates:
        return {
            "status": "blocked",
            "detail": "No cached snapshot with model manifest and safetensors files",
        }
    return {
        "status": "needs_review",
        "detail": "Local snapshot files found; completeness and component pairing are unverified",
        "snapshots": candidates[:5],
    }


def inspect_host(
    *,
    preset: str = "distilled",
    cache_root: Path | None = None,
) -> dict[str, Any]:
    """Return a JSON-compatible, fail-closed report; never enable generation."""
    if preset not in MODEL_IDS:
        raise ValueError("preset must be base or distilled")
    root = (cache_root if cache_root is not None else _default_cache_root()).expanduser()
    checks: dict[str, Any] = {}
    import sys
    checks["python"] = {
        "status": "observed" if sys.version_info >= (3, 11) else "needs_review",
        "version": sys.version.split()[0],
        "upstream_reference": "3.11",
    }
    # Group offloading uses host RAM, so report it without inventing a
    # universal minimum that is not guaranteed by upstream documentation.
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        host_ram = pages * page_size
        if host_ram <= 0:
            raise ValueError("invalid reported RAM")
    except (AttributeError, OSError, ValueError):
        checks["host_ram"] = {"status": "needs_review", "detail": "Host RAM unavailable"}
    else:
        checks["host_ram"] = {"status": "observed", "total_bytes": host_ram}
    for executable in ("ffmpeg", "ffprobe"):
        executable_path = shutil.which(executable)
        checks[executable] = {
            "status": "observed" if executable_path else "blocked",
            "path": executable_path,
        }

    diffusers = _installed_version("diffusers")
    if diffusers is None:
        checks["diffusers"] = {"status": "blocked", "detail": "Not installed"}
    else:
        compatible = _at_least(diffusers, (0, 42, 1))
        checks["diffusers"] = {
            "status": "observed" if compatible else (
                "blocked" if compatible is False else "needs_review"
            ),
            "version": diffusers,
            "minimum": "0.42.1",
        }

    torch_version = _installed_version("torch")
    checks["torch"] = {
        "status": "observed" if torch_version else "blocked",
        "version": torch_version,
        "upstream_reference": "2.7.0 (not a guarantee for this GPU)",
    }
    try:
        torch = importlib.import_module("torch")
    except (ImportError, OSError) as exc:
        checks["cuda"] = {"status": "blocked", "detail": f"Torch unavailable: {type(exc).__name__}"}
    else:
        try:
            available = bool(torch.cuda.is_available())
            if not available:
                checks["cuda"] = {"status": "blocked", "detail": "CUDA device unavailable"}
            else:
                supported = bool(torch.cuda.is_bf16_supported())
                device = torch.cuda.current_device()
                props = torch.cuda.get_device_properties(device)
                details = {
                    "status": "observed" if supported else "blocked",
                    "bf16_supported": supported,
                    "device_name": str(props.name),
                    "vram_total_bytes": int(props.total_memory),
                    "torch_cuda_version": str(torch.version.cuda),
                }
                try:
                    free, total = torch.cuda.mem_get_info(device)
                    details["vram_free_bytes"] = int(free)
                    details["vram_reported_total_bytes"] = int(total)
                except (AttributeError, RuntimeError, TypeError):
                    details["vram_free_bytes"] = None
                checks["cuda"] = details
        except (AttributeError, AssertionError, RuntimeError, OSError) as exc:
            checks["cuda"] = {
                "status": "blocked",
                "detail": f"CUDA inspection failed: {type(exc).__name__}",
            }

    checks["model_cache"] = _check_model_cache(MODEL_IDS[preset], root)
    blocked = sorted(name for name, check in checks.items() if check["status"] == "blocked")
    return {
        "adapter_id": "wan_animate_2",
        "preset": preset,
        "model_id": MODEL_IDS[preset],
        "cache_root": str(root),
        "checks": checks,
        "blockers": blocked,
        "status": "blocked" if blocked else "needs_gpu_render_and_visual_review",
        "generation_ready": False,
        "side_effects": "No checkpoints loaded or downloaded; no render started",
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preset", choices=tuple(MODEL_IDS), default="distilled")
    parser.add_argument("--cache-root", type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(
        inspect_host(preset=args.preset, cache_root=args.cache_root),
        indent=2, sort_keys=True,
    ))


if __name__ == "__main__":
    main()
