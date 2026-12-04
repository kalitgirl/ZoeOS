"""Synthetic symmetric quantization diagnostics; no model or GPU claims."""
from __future__ import annotations

import math

MAX_VALUES = 65536


def inspect_quantization(values: tuple[float, ...], bits: int) -> dict:
    """Compare float32 payload size with a hypothetical packed integer payload.

    Uses one shared scale and signed symmetric codes. This is a numerical
    reference, not a backend quantizer, kernel benchmark or allocation estimate.
    """
    if type(bits) is not int or bits not in (4, 8):
        raise ValueError("Only symmetric INT4 and INT8 are modeled")
    if not isinstance(values, tuple) or not 1 <= len(values) <= MAX_VALUES:
        raise ValueError("Expected a bounded, nonempty tuple")
    if any(type(v) not in (float, int) or abs(v) > 1e30 or not math.isfinite(v) for v in values):
        raise ValueError("Expected finite bounded numeric values")
    limit = (1 << (bits - 1)) - 1
    peak = max(abs(v) for v in values)
    scale = peak / limit if peak else 1.0
    if scale == 0:
        raise ValueError("Scale underflow")
    codes = [max(-limit, min(limit, round(v / scale))) for v in values]
    errors = [abs(v - q * scale) for v, q in zip(values, codes)]
    return {
        "scope": "synthetic_symmetric_quantization_only",
        "bits": bits,
        "samples": len(values),
        "scale": scale,
        "max_absolute_error": max(errors),
        "mean_absolute_error": math.fsum(errors) / len(values),
        "rmse": math.sqrt(math.fsum(e * e for e in errors) / len(values)),
        "float32_reference_payload_bytes": 4 * len(values),
        "hypothetical_packed_payload_bytes": (bits * len(values) + 7) // 8,
        "scale_and_metadata_excluded": True,
        "model_compatibility_verified": False,
        "runtime_memory_verified": False,
        "performance_verified": False,
        "generation_ready": False,
    }
