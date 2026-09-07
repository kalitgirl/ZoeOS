from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from .change_impact import (
    ChangeImpactError,
    evaluate_change_impact,
    load_change_impact_policy,
)

SEAL_SCHEMA = "zoeos.change-impact-seal.v1"
VERIFICATION_SCHEMA = "zoeos.change-impact-seal-verification.v1"
_AUTHORITY = {
    "mode": "advisory_validation_only",
    "may_execute_commands": False,
    "may_edit_files": False,
    "may_stage_or_push": False,
    "may_merge": False,
    "may_promote": False,
}


class ChangeImpactSealError(ValueError):
    pass


def _canonical(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _fingerprint(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload)).hexdigest()


def _without_fingerprint(payload: Mapping[str, Any]) -> dict[str, Any]:
    material = dict(payload)
    material.pop("fingerprint_sha256", None)
    return material


def _policy_fingerprint(policy: Mapping[str, Any]) -> str:
    return _fingerprint(dict(policy))


def build_change_impact_seal(
    project_root: str | Path,
    *,
    touched_files: Sequence[str],
    declared_tests: Sequence[str],
) -> dict[str, Any]:
    """Seal the exact project-aware change-impact decision for a proposed change.

    This is inspection-only evidence. It does not run tests, edit files, stage
    changes, or grant execution/promotion authority.
    """
    root = Path(project_root).resolve()
    try:
        policy = load_change_impact_policy(root / "CHANGE_IMPACT_POLICY.json")
        evidence = evaluate_change_impact(policy, touched_files, declared_tests)
    except (ChangeImpactError, OSError, UnicodeError) as exc:
        raise ChangeImpactSealError(f"change_impact_unavailable:{exc}") from exc

    blockers = [
        *(f"missing_required_test:{item}" for item in evidence["missing_required_tests"]),
        *(f"uncovered_file:{item}" for item in evidence["uncovered_files"]),
    ]
    if blockers or evidence.get("valid") is not True:
        raise ChangeImpactSealError("change_impact_invalid:" + "|".join(sorted(blockers)))

    seal: dict[str, Any] = {
        "schema": SEAL_SCHEMA,
        "policy_path": "CHANGE_IMPACT_POLICY.json",
        "policy_version": policy["version"],
        "policy_fingerprint_sha256": _policy_fingerprint(policy),
        "touched_files": list(evidence["touched_files"]),
        "declared_tests": list(evidence["declared_tests"]),
        "change_impact_evidence": evidence,
        "valid_for_trusted_build_handoff": True,
        "authority": dict(_AUTHORITY),
    }
    seal["fingerprint_sha256"] = _fingerprint(seal)
    return seal


def verify_change_impact_seal(
    project_root: str | Path,
    seal: Mapping[str, Any],
    *,
    touched_files: Sequence[str],
    declared_tests: Sequence[str],
) -> dict[str, Any]:
    """Recompute current impact evidence and reject stale/tampered handoff evidence."""
    root = Path(project_root).resolve()
    supplied = dict(seal or {})
    blockers: list[str] = []

    claimed_fingerprint = str(supplied.get("fingerprint_sha256") or "")
    if claimed_fingerprint != _fingerprint(_without_fingerprint(supplied)):
        blockers.append("seal_fingerprint_mismatch")
    if supplied.get("schema") != SEAL_SCHEMA:
        blockers.append("seal_schema_mismatch")
    if supplied.get("valid_for_trusted_build_handoff") is not True:
        blockers.append("seal_not_valid_for_trusted_build_handoff")
    if supplied.get("authority") != _AUTHORITY:
        blockers.append("seal_authority_escalation")

    current_policy = None
    current_evidence = None
    try:
        current_policy = load_change_impact_policy(root / "CHANGE_IMPACT_POLICY.json")
        current_evidence = evaluate_change_impact(current_policy, touched_files, declared_tests)
    except (ChangeImpactError, OSError, UnicodeError) as exc:
        blockers.append(f"change_impact_revalidation_failed:{exc.__class__.__name__}")

    if current_policy is not None:
        if supplied.get("policy_version") != current_policy["version"]:
            blockers.append("change_impact_policy_version_drift")
        if supplied.get("policy_fingerprint_sha256") != _policy_fingerprint(current_policy):
            blockers.append("change_impact_policy_fingerprint_drift")

    if current_evidence is not None:
        if current_evidence.get("valid") is not True:
            blockers.append("current_change_impact_invalid")
        if supplied.get("touched_files") != current_evidence["touched_files"]:
            blockers.append("touched_files_drift")
        if supplied.get("declared_tests") != current_evidence["declared_tests"]:
            blockers.append("declared_tests_drift")
        if supplied.get("change_impact_evidence") != current_evidence:
            blockers.append("change_impact_evidence_drift")

    result: dict[str, Any] = {
        "schema": VERIFICATION_SCHEMA,
        "seal_fingerprint_sha256": claimed_fingerprint,
        "seal_integrity_ok": "seal_fingerprint_mismatch" not in blockers,
        "current_policy_fingerprint_sha256": (
            _policy_fingerprint(current_policy) if current_policy is not None else None
        ),
        "current_change_impact_fingerprint_sha256": (
            current_evidence.get("fingerprint_sha256") if current_evidence is not None else None
        ),
        "current_change_impact_valid": bool(
            current_evidence is not None and current_evidence.get("valid") is True
        ),
        "valid_for_trusted_build_handoff": not blockers,
        "blockers": sorted(dict.fromkeys(blockers)),
        "authority": dict(_AUTHORITY),
    }
    result["fingerprint_sha256"] = _fingerprint(result)
    return result
