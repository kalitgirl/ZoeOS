"""Capture workload identity without pretending an unpinned model is reproducible."""
from __future__ import annotations

import hashlib
import json
import platform
from importlib import metadata
from pathlib import Path


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def workload_fingerprint(plan) -> str:
    # Do not persist prompts or input paths in the performance record.
    payload = {
        "adapter": plan.adapter_id, "model_id": plan.model_id,
        "preset": plan.preset, "prompt": plan.prompt,
        "width": plan.width, "height": plan.height, "fps": plan.fps,
        "segment_frame_length": plan.segment_frame_length,
        "num_inference_steps": plan.num_inference_steps,
        "guidance_scale": plan.guidance_scale,
        "reference_sha256": file_sha256(Path(plan.reference_image)),
        "driving_sha256": file_sha256(Path(plan.driving_video)),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode("utf-8")).hexdigest()


def review_worker_evidence(plan, before: str, after: str, telemetry: dict) -> dict:
    """Keep an unpinned run advisory; never manufacture a model revision."""
    reasons = ["exact_loaded_model_revision_unverified", "hardware_identity_unverified"]
    if before != after:
        reasons.append("workload_changed")
    if telemetry.get("scope") != "executor_wall_time_and_artifact":
        reasons.append("unexpected_telemetry_scope")
    return {
        "scope": "worker_evidence_candidate",
        "status": "needs_validation",
        "model_id": plan.model_id,
        "model_revision": None,
        "workload_sha256": before if before == after else None,
        "input_boundary_hashes_match": before == after,
        "reasons": reasons,
        "model_measurement": None,
        "provenance_verified": False,
        "quality_verified": False,
        "generation_ready": False,
    }


def execution_identity(plan, torch, device, dtype, validation) -> dict:
    """Observed descriptors only; do not infer loaded revision from a repository ID."""
    versions = {}
    for name in ("torch", "diffusers"):
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    hardware = {"architecture": platform.machine(), "os": platform.system(), "device_name": None}
    backend = device
    if device == "cuda":
        try:
            hardware["device_name"] = torch.cuda.get_device_name(torch.cuda.current_device())
            backend = "rocm" if getattr(torch.version, "hip", None) else "cuda"
        except Exception:
            backend = None
    return {
        "adapter": plan.adapter_id,
        "model_id": plan.model_id,
        "model_revision": None,
        "backend_observed": backend,
        "requested_component_dtype": str(dtype),
        "runtime_versions": versions,
        "python_version": platform.python_version(),
        "hardware_descriptors": hardware,
        "width_requested": plan.width,
        "height_requested": plan.height,
        "fps_requested": plan.fps,
        "segment_frame_length": plan.segment_frame_length,
        "num_inference_steps": plan.num_inference_steps,
        "decoded_frames": validation.get("decoded_frames") if isinstance(validation, dict) else None,
    }
