"""Bind ZoeOS next-step planning to a verified, unchanged project-state anchor.

This module is deliberately read-only. It validates an existing advisory
SafeStepPlanner result, validates/diffs two ProjectStateAnchor snapshots, and
emits a sealed review-only handoff only when the inspected project bytes are
unchanged. It never edits files, executes commands, persists memory, stages,
pushes, merges, deploys, or promotes anything.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Mapping

from .project_state_anchor import diff_project_states, snapshot_project_state
from .safe_step_planner import inspect_and_plan

SCHEMA = "zoeos.anchor-bound-safe-step-plan.v1"
VERIFICATION_SCHEMA = "zoeos.anchor-bound-safe-step-plan-verification.v1"
PLAN_SCHEMA = "zoeos.safe-step-plan.v1"
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_READY_STATUS = "ready_for_review_only_preparation"
_NUMERIC_VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
_PLAN_AUTHORITY_FIELDS = frozenset({
    "may_edit_files", "may_execute_commands", "may_merge", "may_promote", "may_stage_or_push",
})
_CANDIDATE_FIELDS = frozenset({
    "version", "kind", "base_numeric_stable_version", "base_maintenance_version", "base_maintenance_sha256",
})
_MAX_REQUIRED_GATES = 32
_MAX_PROJECT_FILES = 10_000
_MAX_PROJECT_BYTES = 100_000_000
_ANCHOR_GATE = "revalidate_project_state_anchor_before_safe_step_handoff"
_P8_CONTRACT = "zoeos_integration/STABLE_PUBLICATION_CONTRACT_ANCHOR_BOUND_P8.json"
_P8_ARTIFACT = "releases/v0.94.0-p8/ZoeOS_v0.94.0-p8_stable_step.json"
_P8_CHECKSUM = "releases/v0.94.0-p8/SHA256SUMS.txt"


class AnchorBoundPlannerError(ValueError):
    """Raised when a planning or verification input cannot be trusted."""


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise AnchorBoundPlannerError("payload_not_canonical_json") from exc


def _fingerprint(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _without_fingerprint(value: Mapping[str, Any]) -> dict[str, Any]:
    return {key: item for key, item in value.items() if key != "fingerprint_sha256"}


def _authority() -> dict[str, bool]:
    return {
        "may_edit_files": False,
        "may_execute_commands": False,
        "may_merge": False,
        "may_persist_memory": False,
        "may_promote": False,
        "may_stage_or_push": False,
    }


def _seal(value: dict[str, Any]) -> dict[str, Any]:
    value["fingerprint_sha256"] = _fingerprint(value)
    return value


def _validate_scan_limits(max_files: int, max_total_bytes: int) -> None:
    for name, value, ceiling in (
        ("max_files", max_files, _MAX_PROJECT_FILES),
        ("max_total_bytes", max_total_bytes, _MAX_PROJECT_BYTES),
    ):
        if type(value) is not int or not 1 <= value <= ceiling:
            raise AnchorBoundPlannerError(f"scan_{name}_out_of_bounds")


def _validate_plan(plan: Mapping[str, Any]) -> None:
    if not isinstance(plan, Mapping) or plan.get("schema") != PLAN_SCHEMA:
        raise AnchorBoundPlannerError("plan_schema_mismatch")
    expected = plan.get("fingerprint_sha256")
    if type(expected) is not str or _HEX64.fullmatch(expected) is None:
        raise AnchorBoundPlannerError("plan_fingerprint_invalid")
    if _fingerprint(_without_fingerprint(plan)) != expected:
        raise AnchorBoundPlannerError("plan_fingerprint_mismatch")

    authority = plan.get("authority")
    if not isinstance(authority, Mapping):
        raise AnchorBoundPlannerError("plan_authority_missing")
    if set(authority) != _PLAN_AUTHORITY_FIELDS or any(value is not False for value in authority.values()):
        raise AnchorBoundPlannerError("plan_authority_escalation")

    # Genuine SafeStepPlanner failures deliberately omit candidates and gates.
    # Fingerprint and authority checks still apply before retaining the failure.
    if plan.get("status") != _READY_STATUS:
        return
    if "reason" in plan:
        raise AnchorBoundPlannerError("plan_ready_with_blocking_reason")

    gates = plan.get("required_gates")
    if type(gates) is not list or not gates or len(gates) > _MAX_REQUIRED_GATES:
        raise AnchorBoundPlannerError("plan_required_gates_missing")
    if not all(type(item) is str and item and item == item.strip() and len(item) <= 160 for item in gates):
        raise AnchorBoundPlannerError("plan_required_gate_invalid")
    if len(gates) != len(set(gates)):
        raise AnchorBoundPlannerError("plan_required_gates_not_unique")


def _base_matches_anchor(plan: Mapping[str, Any], current_anchor: Mapping[str, Any]) -> None:
    candidate = plan.get("candidate")
    if not isinstance(candidate, Mapping):
        raise AnchorBoundPlannerError("plan_candidate_missing")
    if set(candidate) != _CANDIDATE_FIELDS or not all(
        type(value) is str and 0 < len(value) <= 160 for value in candidate.values()
    ):
        raise AnchorBoundPlannerError("plan_candidate_shape_invalid")
    if candidate["kind"] != "numeric_stable_candidate":
        raise AnchorBoundPlannerError("plan_candidate_kind_invalid")
    numeric = _NUMERIC_VERSION.fullmatch(candidate["base_numeric_stable_version"])
    if numeric is None:
        raise AnchorBoundPlannerError("plan_candidate_numeric_base_invalid")
    major, minor, _patch = (int(part) for part in numeric.groups())
    if candidate["version"] != f"{major}.{minor + 1}.0":
        raise AnchorBoundPlannerError("plan_candidate_successor_invalid")
    if re.fullmatch(re.escape(candidate["base_numeric_stable_version"]) + r"-p[1-9][0-9]*",
                    candidate["base_maintenance_version"]) is None:
        raise AnchorBoundPlannerError("plan_candidate_lineage_invalid")
    if candidate.get("base_maintenance_version") != current_anchor.get("stable_version"):
        raise AnchorBoundPlannerError("plan_stable_base_version_mismatch")
    if candidate.get("base_maintenance_sha256") != current_anchor.get("stable_artifact_sha256"):
        raise AnchorBoundPlannerError("plan_stable_base_digest_mismatch")


def _blocked(
    reason: str,
    *,
    plan: Mapping[str, Any],
    current_anchor: Mapping[str, Any],
    delta: Mapping[str, Any],
) -> dict[str, Any]:
    return _seal(
        {
            "schema": SCHEMA,
            "status": "blocked",
            "reason": reason,
            "stable_repository": current_anchor["stable_repository"],
            "stable_version": current_anchor["stable_version"],
            "stable_artifact_sha256": current_anchor["stable_artifact_sha256"],
            "plan_fingerprint_sha256": plan["fingerprint_sha256"],
            "project_state_fingerprint_sha256": current_anchor["fingerprint_sha256"],
            "tree_fingerprint_sha256": current_anchor["tree_fingerprint_sha256"],
            "current_repository_commit_sha": current_anchor["current_repository_commit_sha"],
            "repository_commit_role": "external_reference_only",
            "repository_commit_matches_tree_verified": False,
            "source_delta_fingerprint_sha256": delta["fingerprint_sha256"],
            "delta": _seal({
                "change_count": delta["change_count"],
                "added": list(delta["added"]),
                "removed": list(delta["removed"]),
                "modified": list(delta["modified"]),
            }),
            "authority": _authority(),
            "learning_hook": {
                "evidence_kind": "anchor_bound_safe_step_preparation",
                "outcome": "failure",
                "reason": reason,
                "next_safe_action": (
                    "review_project_state_delta_before_next_step"
                    if delta["change_count"]
                    else "review_upstream_plan_before_next_step"
                ),
                "reusable_rules": [
                    "Never prepare a new safe step from an unreviewed project-state delta.",
                    "Keep repository commit references separate from inspected-tree verification.",
                    "Persist preparation evidence only through an independently reviewed learning boundary.",
                ],
                "persistence_authority": False,
            },
        }
    )


def prepare_anchor_bound_plan(
    plan: Mapping[str, Any],
    retained_anchor: Mapping[str, Any],
    current_anchor: Mapping[str, Any],
) -> dict[str, Any]:
    """Bind supplied snapshots for review; only revalidation proves fresh state."""
    _validate_plan(plan)
    delta = diff_project_states(retained_anchor, current_anchor)

    if plan.get("status") != _READY_STATUS:
        return _blocked(
            "upstream_plan_not_ready_for_review_only_preparation",
            plan=plan,
            current_anchor=current_anchor,
            delta=delta,
        )

    _base_matches_anchor(plan, current_anchor)
    if delta["change_count"]:
        return _blocked(
            "project_state_delta_requires_review",
            plan=plan,
            current_anchor=current_anchor,
            delta=delta,
        )

    required_gates = list(plan["required_gates"])
    if _ANCHOR_GATE not in required_gates:
        required_gates.append(_ANCHOR_GATE)
    if len(required_gates) > _MAX_REQUIRED_GATES:
        raise AnchorBoundPlannerError("plan_required_gates_exceed_bound_with_anchor")

    return _seal(
        {
            "schema": SCHEMA,
            "status": "ready_for_explicit_review",
            "scope": "anchor_bound_review_only_safe_step_preparation",
            "stable_repository": current_anchor["stable_repository"],
            "stable_version": current_anchor["stable_version"],
            "stable_artifact_sha256": current_anchor["stable_artifact_sha256"],
            "plan_fingerprint_sha256": plan["fingerprint_sha256"],
            "project_state_fingerprint_sha256": current_anchor["fingerprint_sha256"],
            "tree_fingerprint_sha256": current_anchor["tree_fingerprint_sha256"],
            "retained_project_state_fingerprint_sha256": retained_anchor["fingerprint_sha256"],
            "delta_fingerprint_sha256": delta["fingerprint_sha256"],
            "current_repository_commit_sha": current_anchor["current_repository_commit_sha"],
            "repository_commit_role": "external_reference_only",
            "repository_commit_matches_tree_verified": False,
            "candidate": json.loads(_canonical(plan["candidate"])),
            "required_gates": required_gates,
            "authority": _authority(),
            "learning_hook": {
                "evidence_kind": "anchor_bound_safe_step_preparation",
                "outcome": "success",
                "next_safe_action": "review_anchor_bound_plan_before_any_implementation",
                "reusable_rules": [
                    "Bind next-step preparation to an exact verified stable artifact and inspected-tree fingerprint.",
                    "Re-scan the project state before handoff; any byte drift returns the step to review.",
                    "Keep repository commit references separate from inspected-tree verification.",
                    "Treat successful preparation as evidence, not permission to edit, execute, persist, merge, or promote.",
                ],
                "persistence_authority": False,
            },
        }
    )


def _validate_bundle_fingerprint(bundle: Mapping[str, Any]) -> None:
    if not isinstance(bundle, Mapping) or bundle.get("schema") != SCHEMA:
        raise AnchorBoundPlannerError("bundle_schema_mismatch")
    expected = bundle.get("fingerprint_sha256")
    if type(expected) is not str or _HEX64.fullmatch(expected) is None:
        raise AnchorBoundPlannerError("bundle_fingerprint_invalid")
    if _fingerprint(_without_fingerprint(bundle)) != expected:
        raise AnchorBoundPlannerError("bundle_fingerprint_mismatch")


def revalidate_anchor_bound_plan(
    bundle: Mapping[str, Any],
    plan: Mapping[str, Any],
    retained_anchor: Mapping[str, Any],
    project_root: str | Path,
    *,
    stable_artifact: str,
    stable_checksum: str,
    current_repository_commit_sha: str,
    max_files: int = _MAX_PROJECT_FILES,
    max_total_bytes: int = _MAX_PROJECT_BYTES,
) -> dict[str, Any]:
    """Re-scan workspace bytes and reconstruct a ready bundle before handoff.

    Caller-supplied snapshots cannot substitute for the fresh filesystem scan.
    Verification is point-in-time review evidence, never execution permission.
    """
    _validate_scan_limits(max_files, max_total_bytes)
    _validate_bundle_fingerprint(bundle)
    if bundle.get("status") != "ready_for_explicit_review" or "reason" in bundle:
        raise AnchorBoundPlannerError("bundle_not_ready")
    _validate_plan(plan)
    current_anchor = snapshot_project_state(
        project_root,
        stable_artifact=stable_artifact,
        stable_checksum=stable_checksum,
        current_repository_commit_sha=current_repository_commit_sha,
        max_files=max_files,
        max_total_bytes=max_total_bytes,
    )
    reconstructed = prepare_anchor_bound_plan(plan, retained_anchor, current_anchor)
    if reconstructed.get("status") != "ready_for_explicit_review" or "reason" in reconstructed:
        raise AnchorBoundPlannerError(reconstructed.get("reason", "bundle_not_ready"))
    if _canonical(bundle) != _canonical(reconstructed):
        raise AnchorBoundPlannerError("bundle_reconstruction_mismatch")
    return _seal(
        {
            "schema": VERIFICATION_SCHEMA,
            "verified": True,
            "workspace_rescanned": True,
            "bundle_fingerprint_sha256": bundle["fingerprint_sha256"],
            "plan_fingerprint_sha256": plan["fingerprint_sha256"],
            "project_state_fingerprint_sha256": current_anchor["fingerprint_sha256"],
            "authority": _authority(),
        }
    )


def inspect_and_prepare_anchor_bound_plan(
    project_root: str | Path,
    *,
    plan: Mapping[str, Any],
    retained_anchor: Mapping[str, Any],
    stable_artifact: str,
    stable_checksum: str,
    current_repository_commit_sha: str,
    max_files: int = _MAX_PROJECT_FILES,
    max_total_bytes: int = _MAX_PROJECT_BYTES,
) -> dict[str, Any]:
    """Re-scan the local project read-only, then bind or block the advisory plan."""
    _validate_scan_limits(max_files, max_total_bytes)
    _validate_plan(plan)
    current_anchor = snapshot_project_state(
        project_root,
        stable_artifact=stable_artifact,
        stable_checksum=stable_checksum,
        current_repository_commit_sha=current_repository_commit_sha,
        max_files=max_files,
        max_total_bytes=max_total_bytes,
    )
    return prepare_anchor_bound_plan(plan, retained_anchor, current_anchor)


def inspect_and_plan_from_verified_p8(
    project_root: str | Path,
    *,
    memory_path: str = "zoeos_integration/SAFE_STEP_LEARNING_MEMORY_V0940P3.json",
) -> dict[str, Any]:
    """Use the existing verifier/planner with explicit immutable p8 inputs.

    This pinned history is a planning base, not a claim that p8 is the latest
    repository release. Historical planner defaults and release bytes stay intact.
    """
    return inspect_and_plan(
        project_root, _P8_CONTRACT, _P8_ARTIFACT, _P8_CHECKSUM, memory_path,
    )
