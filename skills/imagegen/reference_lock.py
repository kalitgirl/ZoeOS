"""Deterministic local reference routing for Zoe ImageGen.

v0.5 keeps identity, style and composition controls separate. Identity and
style references receive deterministic normalized fusion weights. Composition
uses a deterministic primary structural reference for a local ControlNet path
while preserving any secondary composition references for later multi-control
fusion rather than silently claiming they were consumed.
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
        return {
            "source": self.source,
            "role": self.role,
            "strength": self.strength,
            "index": self.index,
        }


def _local_file(source: str) -> str:
    raw = source.strip()
    if not raw:
        raise ReferenceLockError("reference source must not be empty")
    if "://" in raw:
        raise ReferenceLockError("Reference Lock v0.5 requires local reference files")
    path = Path(raw).expanduser().resolve()
    if not path.exists():
        raise ReferenceLockError(f"reference file does not exist: {path}")
    if not path.is_file():
        raise ReferenceLockError(f"reference source must be a file: {path}")
    return str(path)


def _ordered(refs: list[LockedReference]) -> list[LockedReference]:
    return sorted(refs, key=lambda ref: (-ref.strength, ref.index, ref.source))


def _weighted(refs: list[LockedReference]) -> list[dict[str, Any]]:
    refs = _ordered(refs)
    if not refs:
        return []
    total = sum(ref.strength for ref in refs)
    if total <= 0.0:
        weight = 1.0 / len(refs)
        return [ref.as_dict() | {"fusion_weight": weight} for ref in refs]
    return [ref.as_dict() | {"fusion_weight": ref.strength / total} for ref in refs]


def _weighted_role(refs: list[LockedReference], method: str) -> dict[str, Any]:
    fused = _weighted(refs)
    return {
        "primary": fused[0] if fused else None,
        "secondary": fused[1:] if len(fused) > 1 else [],
        "fusion_inputs": fused,
        "execution_mode": method if len(fused) == 1 else (f"multi_{method}" if fused else "none"),
        "fusion_weight_sum": sum(item["fusion_weight"] for item in fused),
    }


def build_reference_lock_plan(references: Iterable[dict[str, Any]]) -> dict[str, Any]:
    locked: list[LockedReference] = []
    for index, item in enumerate(references):
        role = str(item.get("role", "content")).strip().lower()
        strength = float(item.get("strength", 1.0))
        if not 0.0 <= strength <= 1.0:
            raise ReferenceLockError("reference strength must be between 0 and 1")
        locked.append(
            LockedReference(
                source=_local_file(str(item.get("source", ""))),
                role=role,
                strength=strength,
                index=index,
            )
        )

    identity = _weighted_role([ref for ref in locked if ref.role == "identity"], "ip_adapter")
    identity["secondary_fusion"] = "enabled" if identity["secondary"] else "not_needed"

    style = _weighted_role([ref for ref in locked if ref.role == "style"], "style_ip_adapter")
    style["secondary_fusion"] = "enabled" if style["secondary"] else "not_needed"

    composition_refs = _ordered([ref for ref in locked if ref.role == "composition"])
    composition = {
        "primary": composition_refs[0].as_dict() if composition_refs else None,
        "secondary": [ref.as_dict() for ref in composition_refs[1:]],
        "execution_mode": "controlnet" if composition_refs else "none",
        "secondary_fusion": "planned_not_executed" if len(composition_refs) > 1 else "not_needed",
    }

    payload = {
        "schema": "zoeos.imagegen.reference-lock.v3",
        "identity": identity,
        "style": style,
        "composition": composition,
        "other_roles": {
            role: [ref.as_dict() for ref in locked if ref.role == role]
            for role in ("subject", "content")
        },
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload
