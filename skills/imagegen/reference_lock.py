"""Deterministic local reference routing for Zoe ImageGen.

v0.4 promotes identity references from primary-only routing to a deterministic
multi-reference fusion plan. Every identity reference receives a normalized
weight; execution can pass the complete ordered set to a compatible local
IP-Adapter pipeline instead of silently discarding secondary references.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


class ReferenceLockError(ValueError):
    """Raised when reference material cannot be used truthfully and locally."""


@dataclass(frozen=True)
class LockedReference:
    source: str
    role: str
    strength: float
    index: int

    def as_dict(self) -> dict[str, Any]:
        return {"source": self.source, "role": self.role, "strength": self.strength, "index": self.index}


def _local_file(source: str) -> str:
    raw = source.strip()
    if not raw:
        raise ReferenceLockError("reference source must not be empty")
    if "://" in raw:
        raise ReferenceLockError("Reference Lock v0.4 requires local reference files")
    path = Path(raw).expanduser().resolve()
    if not path.exists():
        raise ReferenceLockError(f"reference file does not exist: {path}")
    if not path.is_file():
        raise ReferenceLockError(f"reference source must be a file: {path}")
    return str(path)


def _identity_fusion(identity: list[LockedReference]) -> list[dict[str, Any]]:
    if not identity:
        return []
    total = sum(ref.strength for ref in identity)
    if total <= 0.0:
        weight = 1.0 / len(identity)
        return [ref.as_dict() | {"fusion_weight": weight} for ref in identity]
    return [ref.as_dict() | {"fusion_weight": ref.strength / total} for ref in identity]


def build_reference_lock_plan(references: Iterable[dict[str, Any]]) -> dict[str, Any]:
    locked: list[LockedReference] = []
    for index, item in enumerate(references):
        role = str(item.get("role", "content")).strip().lower()
        strength = float(item.get("strength", 1.0))
        if not 0.0 <= strength <= 1.0:
            raise ReferenceLockError("reference strength must be between 0 and 1")
        locked.append(LockedReference(_local_file(str(item.get("source", ""))), role, strength, index))

    identity = [ref for ref in locked if ref.role == "identity"]
    identity.sort(key=lambda ref: (-ref.strength, ref.index, ref.source))
    fused = _identity_fusion(identity)
    primary = fused[0] if fused else None
    secondary = fused[1:] if len(fused) > 1 else []

    payload = {
        "schema": "zoeos.imagegen.reference-lock.v2",
        "identity": {
            "primary": primary,
            "secondary": secondary,
            "fusion_inputs": fused,
            "execution_mode": "multi_ip_adapter" if len(fused) > 1 else ("primary_ip_adapter" if fused else "none"),
            "secondary_fusion": "enabled" if len(fused) > 1 else "not_needed",
            "fusion_weight_sum": sum(item["fusion_weight"] for item in fused),
        },
        "other_roles": {role: [ref.as_dict() for ref in locked if ref.role == role] for role in ("subject", "style", "composition", "content")},
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload
