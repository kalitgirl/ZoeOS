"""Read-only stable maintenance artifact auditor.

Validates bounded ZoeOS maintenance artifacts before they are accepted as
inputs to later Evolution orchestration. This module intentionally grants no
write, execution, approval, git, deployment, or promotion authority.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from typing import Any

FORBIDDEN_TRUE = {
    "may_edit_source", "may_execute_commands", "may_approve", "may_self_approve",
    "may_write_learning", "may_commit", "may_push", "may_merge", "may_deploy",
    "may_promote",
}
REQUIRED_VALIDATION = {
    "python -m unittest tests.test_evolution_post_outcome_handoff -v",
    "python -m unittest discover -s tests -p 'test_evolution*.py' -v",
    "exact corrected head GitHub runtime validation",
    "exact corrected head GitHub source snapshot",
    "exact corrected head ZoeSurfaceCorrect integration",
}

def canonical_fingerprint(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(encoded).hexdigest()

class StableArtifactAuditor:
    def __init__(self, expected_base_version: str, expected_base_sha256: str) -> None:
        self.expected_base_version = expected_base_version
        self.expected_base_sha256 = expected_base_sha256

    def audit(self, artifact: dict[str, Any], expected_sha256: str | None = None) -> dict[str, Any]:
        if artifact.get("schema") != "zoeos.stable-maintenance-step.v1":
            raise ValueError("unsupported stable maintenance schema")
        base = artifact.get("stable_base") or {}
        if base.get("version") != self.expected_base_version:
            raise ValueError("stable base version mismatch")
        if base.get("artifact_sha256") != self.expected_base_sha256 or base.get("immutable") is not True:
            raise ValueError("stable base integrity mismatch")
        authority = artifact.get("authority") or {}
        escalated = sorted(k for k in FORBIDDEN_TRUE if authority.get(k) is True)
        if artifact.get("authority_added") is not False or escalated:
            raise ValueError("maintenance artifact attempts authority escalation")
        required = set(artifact.get("required_validation_before_stable_merge") or [])
        missing = sorted(REQUIRED_VALIDATION - required)
        if missing:
            raise ValueError("missing required validation declarations: " + ", ".join(missing))
        if (artifact.get("next_safe_step_preparation") or {}).get("promotion_authority") is not False:
            raise ValueError("promotion authority must remain false")
        fingerprint = canonical_fingerprint(artifact)
        if expected_sha256 and fingerprint != expected_sha256:
            raise ValueError("artifact fingerprint mismatch")
        return {
            "valid": True,
            "version": artifact.get("version"),
            "stable_base_version": base.get("version"),
            "state_fingerprint": fingerprint,
            "authority_added": False,
            "promotion_authority": False,
        }

    def audit_file(self, path: str | Path, expected_sha256: str | None = None) -> dict[str, Any]:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        return self.audit(payload, expected_sha256)
