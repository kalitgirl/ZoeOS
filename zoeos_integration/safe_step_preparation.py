"""Deterministic review-only preparation packets for the ZoeOS stable build loop."""
from __future__ import annotations

import hashlib
import json
from pathlib import PurePosixPath
from typing import Any, Mapping

from zoeos_integration.project_state_anchor import (
    ProjectStateAnchorError,
    _validate_snapshot,
    diff_project_states,
)

PREPARATION_SCHEMA = "zoeos.safe-step-preparation.v1"
EXPECTED_REPOSITORY = "kalitgirl/ZoeOS"


class SafeStepPreparationError(ValueError):
    """Raised when project-state evidence cannot safely prepare a next step."""


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8", errors="backslashreplace")
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise SafeStepPreparationError("preparation_not_canonical_json") from exc


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _authority() -> dict[str, Any]:
    return {
        "mode": "review_only_preparation",
        "may_execute_commands": False,
        "may_edit_files": False,
        "may_persist_memory": False,
        "may_stage_or_push": False,
        "may_merge": False,
        "may_promote": False,
    }


def _validate(snapshot: Mapping[str, Any], label: str) -> None:
    try:
        _validate_snapshot(snapshot)
    except ProjectStateAnchorError as exc:
        raise SafeStepPreparationError(f"{label}_invalid:{exc}") from exc


def _require_expected_fingerprint(
    snapshot: Mapping[str, Any],
    label: str,
    expected_fingerprint: str,
) -> None:
    if (
        type(expected_fingerprint) is not str
        or len(expected_fingerprint) != 64
        or any(char not in "0123456789abcdef" for char in expected_fingerprint)
    ):
        raise SafeStepPreparationError(f"{label}_expected_fingerprint_invalid")
    if snapshot.get("fingerprint_sha256") != expected_fingerprint:
        raise SafeStepPreparationError(f"{label}_retained_fingerprint_mismatch")


def _packet_fingerprint_payload(packet: Mapping[str, Any]) -> dict[str, Any]:
    payload = {key: value for key, value in packet.items() if key != "fingerprint_sha256"}
    template = dict(payload.get("outcome_record_template", {}))
    template.pop("preparation_fingerprint_sha256", None)
    payload["outcome_record_template"] = template
    return payload


def recompute_preparation_fingerprint(packet: Mapping[str, Any]) -> str:
    """Check a complete sealed packet and return its canonical fingerprint.

    Internal consistency is not authenticity or execution approval. Callers
    must separately compare independently retained evidence before trusting it.
    """
    if not isinstance(packet, Mapping):
        raise SafeStepPreparationError("preparation_packet_not_mapping")
    top_level = packet.get("fingerprint_sha256")
    template = packet.get("outcome_record_template")
    if not isinstance(template, Mapping):
        raise SafeStepPreparationError("preparation_receipt_template_invalid")
    nested = template.get("preparation_fingerprint_sha256")
    for label, value in (("packet", top_level), ("receipt", nested)):
        if (
            type(value) is not str
            or len(value) != 64
            or any(char not in "0123456789abcdef" for char in value)
        ):
            raise SafeStepPreparationError(f"preparation_{label}_fingerprint_invalid")
    if nested != top_level:
        raise SafeStepPreparationError("preparation_fingerprint_reference_mismatch")
    actual = _fingerprint(_packet_fingerprint_payload(packet))
    if actual != top_level:
        raise SafeStepPreparationError("preparation_fingerprint_mismatch")
    return actual


def _raw_delta(previous: Mapping[str, Any], current: Mapping[str, Any]) -> dict[str, Any]:
    before = {item["path"]: item for item in previous["files"]}
    after = {item["path"]: item for item in current["files"]}
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    modified = sorted(path for path in set(before) & set(after) if before[path] != after[path])
    return {
        "added": added,
        "removed": removed,
        "modified": modified,
        "change_count": len(added) + len(removed) + len(modified),
    }


def _is_test_path(path: str) -> bool:
    return "tests" in PurePosixPath(path).parts


def _is_runnable_test_path(path: str) -> bool:
    candidate = PurePosixPath(path)
    name = candidate.name.lower()
    suffix = candidate.suffix.lower()
    if suffix == ".py":
        return (
            name.startswith("test_")
            or name.startswith("smoke_test_")
            or "_test_" in name
            or name.endswith("_test.py")
        )
    if suffix == ".swift":
        return True
    return name.endswith(
        (".test.js", ".test.cjs", ".test.mjs", ".test.ts", ".test.tsx",
         ".spec.js", ".spec.cjs", ".spec.mjs", ".spec.ts", ".spec.tsx")
    )


def _category(path: str) -> str:
    if path.startswith(".github/workflows/"):
        return "workflow"
    if path.startswith("releases/"):
        return "release_evidence"
    if _is_test_path(path):
        return "tests"
    if path.startswith("zoeos_integration/"):
        return "integration"
    if path.startswith("skills/"):
        return "skills"
    if path.startswith("zoeos_ui/") or path.startswith("macOS/") or path.startswith("iOS/"):
        return "ui"
    candidate = PurePosixPath(path)
    doc_name = candidate.name.lower()
    doc_suffix = candidate.suffix.lower()
    if (
        doc_suffix in {".md", ".markdown", ".rst", ".adoc"}
        or doc_name in {"readme", "changelog"}
        or (
            doc_suffix == ".txt"
            and candidate.stem.lower().startswith(("readme", "changelog"))
        )
    ):
        return "docs"
    return "other_source"


def _categorize(paths: list[str]) -> dict[str, list[str]]:
    result = {
        "integration": [],
        "tests": [],
        "skills": [],
        "ui": [],
        "workflow": [],
        "release_evidence": [],
        "docs": [],
        "other_source": [],
    }
    for path in paths:
        result[_category(path)].append(path)
    return result


def _stable_release_prefix(snapshot: Mapping[str, Any]) -> str:
    artifact = str(snapshot["stable_artifact"])
    parent = PurePosixPath(artifact).parent.as_posix()
    if not parent or parent == ".":
        raise SafeStepPreparationError("stable_artifact_parent_invalid")
    return parent + "/"


def _required_validation(categories: Mapping[str, list[str]], delta: Mapping[str, Any]) -> list[str]:
    checks = [
        "python -m compileall -q zoeos_integration tests",
        "python tests/smoke_test_v0940p8_project_state_anchor.py",
        "python tests/smoke_test_v0310_safe_step_orchestrator.py",
        "all tests/smoke_test_v*.py with repository root on PYTHONPATH",
        "exact-candidate GitHub runtime validation and source snapshot before promotion",
    ]
    removed_tests = set(delta["removed"])
    for path in categories["tests"]:
        runnable = _is_runnable_test_path(path)
        if path in removed_tests and runnable:
            checks.append(
                f"review removed test and confirm replacement or retained coverage: {path}"
            )
        elif runnable:
            checks.append(f"execute changed test with repository-declared runner: {path}")
        else:
            checks.append(f"run owning test suite for changed test support file: {path}")
    if categories["skills"]:
        checks.append("python tests/smoke_test_skill_package_layout.py")
    if categories["ui"]:
        checks.append("browser/runtime acceptance appropriate to changed UI surfaces")
    if categories["workflow"]:
        checks.append("manual review of changed .github/workflows entries")
    if categories["release_evidence"]:
        checks.append("release integrity checks for affected release directories")
    for path in categories["other_source"]:
        checks.append(f"run owning compile/test suite for changed source path: {path}")
    return checks


def prepare_safe_step(
    previous_snapshot: Mapping[str, Any],
    current_snapshot: Mapping[str, Any],
    *,
    expected_previous_fingerprint: str,
    expected_current_fingerprint: str,
) -> dict[str, Any]:
    """Prepare a deterministic, non-executable next-step review packet.

    The component validates both ProjectStateAnchor envelopes, recomputes the
    delta, classifies changed paths, protects the immutable stable release
    directory, and declares the validation evidence a later executor must
    collect. It never runs those validations or persists learning itself.
    """
    _validate(previous_snapshot, "previous_snapshot")
    _validate(current_snapshot, "current_snapshot")
    _require_expected_fingerprint(
        previous_snapshot, "previous_snapshot", expected_previous_fingerprint
    )
    _require_expected_fingerprint(
        current_snapshot, "current_snapshot", expected_current_fingerprint
    )

    previous_identity = (
        previous_snapshot["stable_repository"],
        previous_snapshot["stable_version"],
        previous_snapshot["stable_artifact"],
        previous_snapshot["stable_checksum"],
    )
    current_identity = (
        current_snapshot["stable_repository"],
        current_snapshot["stable_version"],
        current_snapshot["stable_artifact"],
        current_snapshot["stable_checksum"],
    )
    if previous_identity != current_identity or current_snapshot["stable_repository"] != EXPECTED_REPOSITORY:
        raise SafeStepPreparationError("stable_release_identity_mismatch")

    same_stable_digest = (
        previous_snapshot["stable_artifact_sha256"]
        == current_snapshot["stable_artifact_sha256"]
    )
    if same_stable_digest:
        try:
            anchored_delta = diff_project_states(previous_snapshot, current_snapshot)
        except ProjectStateAnchorError as exc:
            raise SafeStepPreparationError(f"project_state_delta_invalid:{exc}") from exc
        reduced_delta = {
            "added": list(anchored_delta["added"]),
            "removed": list(anchored_delta["removed"]),
            "modified": list(anchored_delta["modified"]),
            "change_count": anchored_delta["change_count"],
        }
        delta = dict(reduced_delta)
        delta["fingerprint_sha256"] = _fingerprint(reduced_delta)
    else:
        raw = _raw_delta(previous_snapshot, current_snapshot)
        delta = dict(raw)
        delta["fingerprint_sha256"] = _fingerprint(raw)

    changed_paths = sorted(set(delta["added"] + delta["removed"] + delta["modified"]))
    if len(changed_paths) != delta["change_count"]:
        raise SafeStepPreparationError("project_state_delta_path_count_mismatch")
    categories = _categorize(changed_paths)

    stable_prefix = _stable_release_prefix(current_snapshot)
    stable_controls = {
        current_snapshot["stable_artifact"],
        current_snapshot["stable_checksum"],
    }
    protected = sorted(
        path
        for path in changed_paths
        if path.startswith(stable_prefix) or path in stable_controls
    )
    stable_digest_changed = not same_stable_digest
    blocked = bool(protected or stable_digest_changed)

    if blocked and not protected:
        protected = sorted(
            set(
                [current_snapshot["stable_artifact"], current_snapshot["stable_checksum"]]
            )
        )

    status = "blocked" if blocked else "ready_for_review_only_preparation"
    if blocked:
        next_action = "restore_immutable_stable_history_then_reinspect"
        outcome = "blocked_protected_history"
    elif changed_paths:
        next_action = "review_delta_and_run_declared_validation"
        outcome = "delta_review_required"
    else:
        next_action = "select_one_bounded_improvement"
        outcome = "unchanged_state_ready_for_bounded_step"

    result: dict[str, Any] = {
        "schema": PREPARATION_SCHEMA,
        "status": status,
        "stable_repository": current_snapshot["stable_repository"],
        "stable_version": current_snapshot["stable_version"],
        "stable_artifact": current_snapshot["stable_artifact"],
        "stable_artifact_sha256": current_snapshot["stable_artifact_sha256"],
        "from_project_state_fingerprint": previous_snapshot["fingerprint_sha256"],
        "to_project_state_fingerprint": current_snapshot["fingerprint_sha256"],
        "current_repository_commit_sha": current_snapshot["current_repository_commit_sha"],
        "repository_commit_role": current_snapshot["repository_commit_role"],
        "repository_commit_matches_tree_verified": current_snapshot["repository_commit_matches_tree_verified"],
        "delta": delta,
        "changed_paths": changed_paths,
        "change_categories": categories,
        "protected_history_changes": protected,
        "block_reason": "immutable_stable_history_changed" if blocked else None,
        "required_validation": _required_validation(categories, delta),
        "next_safe_action": next_action,
        "outcome_record_template": {
            "result": "pending_validation",
            "required_evidence": [
                "validation_receipt",
                "exact_candidate_state_fingerprint",
            ],
            "bind_to_preparation_fingerprint": True,
            "persistence_authority": False,
        },
        "learning_hook": {
            "evidence_kind": "safe_step_preparation",
            "outcome": outcome,
            "admission_state": "candidate_only",
            "changed_categories": [name for name, paths in categories.items() if paths],
            "reusable_rules": [
                "immutable_stable_history_must_not_be_rewritten",
                "independently_retained_anchor_fingerprints_must_match",
                "validation_outcome_required_before_success_learning",
                "bind_next_step_to_exact_project_state_fingerprint",
                "derive_validation_from_changed_surfaces_and_keep_full_regression_gate",
                "nested_test_directories_are_test_surfaces",
                "runnable_tests_require_focused_execution_but_test_support_files_require_owning_suite_validation",
                "release_evidence_precedes_test_path_heuristics",
                "removed_test_paths_require_replacement_or_retained_coverage_review",
            ],
            "persistence_authority": False,
        },
        "authority": _authority(),
    }
    # Construction omits self-references; public checking requires both.
    packet_fingerprint = _fingerprint(_packet_fingerprint_payload(result))
    result["outcome_record_template"]["preparation_fingerprint_sha256"] = packet_fingerprint
    result["fingerprint_sha256"] = packet_fingerprint
    return result
