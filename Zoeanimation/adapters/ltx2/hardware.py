"""Conservative planning; no inferred GPU readiness or model execution."""
from dataclasses import dataclass, replace
from math import isfinite

from .request import AnimationRequest
from .planning import plan


@dataclass(frozen=True)
class HardwareAssessment:
    backend: str
    vram_gib: float | None
    measured_peak_gib: float | None
    memory_status: str
    execution_ready: bool = False


def assess(backend: str, vram_gib: float | None = None,
           measured_peak_gib: float | None = None) -> HardwareAssessment:
    for value in (vram_gib, measured_peak_gib):
        if value is not None and (not isfinite(value) or value <= 0):
            raise ValueError("Memory values must be finite and positive")
    if backend.lower() != "cuda":
        state = "backend_unverified"
    elif vram_gib is None or measured_peak_gib is None:
        state = "measurement_required"
    elif measured_peak_gib > vram_gib:
        state = "insufficient_vram"
    else:
        state = "measured_peak_within_capacity"
    return HardwareAssessment(backend, vram_gib, measured_peak_gib, state)


def resolution_alternatives(request: AnimationRequest, *,
                            max_output_bytes: int = 512 * 1024**2
                            ) -> tuple[AnimationRequest, ...]:
    """Suggest smaller aligned sizes, preserving exact aspect ratio.

    These are output-buffer alternatives, not predictions of GPU fit.
    The caller must explicitly choose a new request.
    """
    from math import gcd
    common = gcd(request.width, request.height)
    a, b = request.width // common, request.height // common
    results = []
    for factor in (0.75, 0.5, 0.25):
        units = int(common * factor) // 32 * 32
        if units < 32:
            continue
        candidate = replace(request, width=a * units, height=b * units)
        if candidate in results:
            continue
        try:
            plan(candidate, max_output_bytes=max_output_bytes)
        except ValueError:
            continue
        results.append(candidate)
    return tuple(results)
