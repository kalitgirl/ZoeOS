"""Review supplied animation measurements without granting execution permission."""
from dataclasses import asdict, dataclass
from math import isfinite
import re

from .resource_budget import Configuration


@dataclass(frozen=True)
class Environment:
    hardware_id: str
    runtime_id: str
    workload_sha256: str


@dataclass(frozen=True)
class ModelMeasurement:
    configuration: Configuration
    environment: Environment
    scope: str
    artifact_sha256: str
    elapsed_seconds: float
    peak_ram_bytes: int | None = None
    peak_vram_bytes: int | None = None


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def inspect_measurement(request: Configuration, environment: Environment,
                        measurement: ModelMeasurement | None) -> dict:
    """Check exact identity and metric shape, not authenticity or quality."""
    reasons = []
    if not all(isinstance(v, str) and v.strip() for v in
               (environment.hardware_id, environment.runtime_id)) or not _sha(environment.workload_sha256):
        reasons.append("invalid_environment_identity")
    if measurement is None:
        reasons.append("measurement_missing")
    else:
        if measurement.scope != "actual_animation_run":
            reasons.append("not_animation_measurement")
        if measurement.configuration != request:
            reasons.append("configuration_mismatch")
        if measurement.environment != environment:
            reasons.append("environment_mismatch")
        if not _sha(measurement.artifact_sha256):
            reasons.append("invalid_artifact_digest")
        elapsed = measurement.elapsed_seconds
        if type(elapsed) not in (int, float) or not 0 < elapsed <= 1e9 or not isfinite(elapsed):
            reasons.append("invalid_elapsed_seconds")
        for field in ("peak_ram_bytes", "peak_vram_bytes"):
            value = getattr(measurement, field)
            if value is not None and (type(value) is not int or value < 0):
                reasons.append("invalid_" + field)
    matched = not reasons
    return {"scope": "supplied_model_measurement_review", "status": "matched" if matched else "needs_validation",
            "reasons": reasons, "measurement": asdict(measurement) if matched else None,
            "provenance_verified": False, "quality_verified": False,
            "generation_ready": False, "state_modified": False}
