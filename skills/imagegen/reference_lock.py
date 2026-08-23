"""Deterministic local reference routing for Zoe ImageGen.

Reference Lock keeps different visual intentions separate. v0.3 executes one
primary identity reference locally and preserves secondary identity references
for future embedding fusion rather than pretending they were all consumed.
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
        raise ReferenceLockError("Reference Lock v0.3 requires local reference files")
    path = Path(raw).expanduser().resolve()
    if not path.exists():
        raise ReferenceLockError(f"reference file does not exist: {path}")
    if not path.is_file():
        raise ReferenceLockError(f"reference source must be a file: {path}")
    return str(path)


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

    identity = [ref for ref in locked if ref.role == "identity"]
    identity.sort(key=lambda ref: (-ref.strength, ref.index, ref.source))
    primary = identity[0] if identity else None
    secondary = identity[1:] if len(identity) > 1 else []

    payload = {
        "schema": "zoeos.imagegen.reference-lock.v1",
        "identity": {
            "primary": primary.as_dict() if primary else None,
            "secondary": [ref.as_dict() for ref in secondary],
            "execution_mode": "primary_ip_adapter" if primary else "none",
            "secondary_fusion": "planned_not_executed" if secondary else "not_needed",
        },
        "other_roles": {
            role: [ref.as_dict() for ref in locked if ref.role == role]
            for role in ("subject", "style", "composition", "content")
        },
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload
