from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any, Mapping
import argparse
import hashlib
import json
import re
import stat
import sys

PLAN_SCHEMA = "zoeos.safe-step-plan.v1"
MEMORY_SCHEMA = "zoeos.safe-step-learning-memory.v1"
_MAX_MEMORY_ENTRIES = 32
_NUMERIC_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


class SafeStepPlannerError(ValueError):
    """Raised when build-loop planning inputs are unsafe or malformed."""


def _canonical(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _fingerprint(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload)).hexdigest()


def _safe_relative_path(value: Any) -> PurePosixPath:
    raw = str(value or "").strip()
    if not raw:
        raise SafeStepPlannerError("path_missing")
    if "\\" in raw:
        raise SafeStepPlannerError("path_must_use_posix_separators")
    path = PurePosixPath(raw)
    if path.is_absolute():
        raise SafeStepPlannerError("absolute_path_rejected")
    if raw != path.as_posix() or any(part in ("", ".", "..") for part in path.parts):
        raise SafeStepPlannerError("noncanonical_or_traversal_path_rejected")
    return path


def _read_regular_file(root: Path, relative: PurePosixPath) -> bytes:
    current = Path(root)
    for index, part in enumerate(relative.parts):
        current = current / part
        try:
            info = current.lstat()
        except OSError as exc:
            raise SafeStepPlannerError(
                f"referenced_file_missing:{relative.as_posix()}"
            ) from exc
        if stat.S_ISLNK(info.st_mode):
            raise SafeStepPlannerError(f"symlink_rejected:{relative.as_posix()}")
        if index < len(relative.parts) - 1 and not stat.S_ISDIR(info.st_mode):
            raise SafeStepPlannerError(
                f"path_component_not_directory:{relative.as_posix()}"
            )
        if index == len(relative.parts) - 1 and not stat.S_ISREG(info.st_mode):
            raise SafeStepPlannerError(
                f"referenced_path_not_regular_file:{relative.as_posix()}"
            )
    try:
        return current.read_bytes()
    except OSError as exc:
        raise SafeStepPlannerError(
            f"referenced_file_unreadable:{relative.as_posix()}"
        ) from exc


def _read_json(root: Path, relative: PurePosixPath, label: str) -> Mapping[str, Any]:
    raw = _read_regular_file(root, relative)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SafeStepPlannerError(f"{label}_invalid_json") from exc
    if not isinstance(payload, Mapping):
        raise SafeStepPlannerError(f"{label}_must_be_object")
    return payload


def _normalize_memory(memory: Mapping[str, Any]) -> dict[str, Any]:
    if memory.get("schema") != MEMORY_SCHEMA:
        raise SafeStepPlannerError("memory_schema_mismatch")
    entries = memory.get("entries")
    if not isinstance(entries, list):
        raise SafeStepPlannerError("memory_entries_must_be_array")
    if len(entries) > _MAX_MEMORY_ENTRIES:
        raise SafeStepPlannerError("memory_entries_exceed_bound")

    normalized_entries: list[dict[str, Any]] = []
    expected_sequence = 1
    for raw in entries:
        if not isinstance(raw, Mapping):
            raise SafeStepPlannerError("memory_entry_must_be_object")
        sequence = raw.get("sequence")
        if sequence != expected_sequence:
            raise SafeStepPlannerError(
                f"memory_sequence_not_contiguous:expected_{expected_sequence}:got_{sequence}"
            )
        result = str(raw.get("result") or "").strip()
        if result not in {"success", "failure"}:
            raise SafeStepPlannerError(f"memory_result_invalid:{sequence}")
        evidence_id = str(raw.get("evidence_id") or "").strip()
        finding = str(raw.get("finding") or "").strip()
        if not evidence_id or len(evidence_id) > 160:
            raise SafeStepPlannerError(f"memory_evidence_id_invalid:{sequence}")
        if not finding or len(finding) > 1000:
            raise SafeStepPlannerError(f"memory_finding_invalid:{sequence}")
        raw_rules = raw.get("learning_rules", [])
        if not isinstance(raw_rules, list) or len(raw_rules) > 8:
            raise SafeStepPlannerError(f"memory_learning_rules_invalid:{sequence}")
        rules: list[str] = []
        for item in raw_rules:
            rule = str(item or "").strip()
            if not rule or len(rule) > 500:
                raise SafeStepPlannerError(
                    f"memory_learning_rule_invalid:{sequence}"
                )
            rules.append(rule)
        normalized_entries.append(
            {
                "sequence": sequence,
                "result": result,
                "evidence_id": evidence_id,
                "finding": finding,
                "learning_rules": rules,
            }
        )
        expected_sequence += 1

    return {
        "schema": MEMORY_SCHEMA,
        "memory_id": str(memory.get("memory_id") or "").strip(),
        "entries": normalized_entries,
    }


def _next_minor_version(version: str) -> str:
    match = _NUMERIC_VERSION_RE.fullmatch(version)
    if not match:
        raise SafeStepPlannerError("numeric_stable_version_invalid")
    major, minor, _patch = (int(part) for part in match.groups())
    return f"{major}.{minor + 1}.0"


def _authority() -> dict[str, bool]:
    return {
        "may_edit_files": False,
        "may_execute_commands": False,
        "may_merge": False,
        "may_promote": False,
        "may_stage_or_push": False,
    }


def _blocked(reason: str, *, memory: Mapping[str, Any] | None = None) -> dict[str, Any]:
    learned_rules: list[str] = []
    if memory is not None:
        for entry in memory.get("entries", []):
            for rule in entry.get("learning_rules", []):
                if rule not in learned_rules:
                    learned_rules.append(rule)
    plan: dict[str, Any] = {
        "schema": PLAN_SCHEMA,
        "status": "blocked",
        "reason": reason,
        "authority": _authority(),
        "learning_hook": {
            "observed_state": "safe_step_preflight_blocked",
            "reusable_rules": learned_rules[:12],
            "next_safe_action": "review_failed_build_evidence",
        },
    }
    plan["fingerprint_sha256"] = _fingerprint(plan)
    return plan


def build_plan(
    publication_evidence: Mapping[str, Any],
    latest_step_payload: Mapping[str, Any],
    latest_step_verification: Mapping[str, Any],
    memory: Mapping[str, Any],
) -> dict[str, Any]:
    normalized_memory = _normalize_memory(memory)

    if publication_evidence.get("status") != "verified":
        return _blocked("publication_contract_not_verified", memory=normalized_memory)
    if latest_step_verification.get("verified") is not True:
        return _blocked("latest_stable_artifact_not_verified", memory=normalized_memory)

    latest_version = str(latest_step_payload.get("version") or "").strip()
    if latest_step_payload.get("schema") != "zoeos.stable-maintenance-step.v1":
        return _blocked("latest_stable_artifact_schema_mismatch", memory=normalized_memory)
    if not latest_version:
        return _blocked("latest_stable_artifact_version_missing", memory=normalized_memory)

    chain = publication_evidence.get("maintenance_chain")
    if not isinstance(chain, list) or not chain:
        return _blocked("publication_contract_has_no_maintenance_chain", memory=normalized_memory)
    latest_contract_version = str(chain[-1].get("version") or "").strip()
    latest_contract_digest = str(chain[-1].get("artifact_sha256") or "").strip()
    if latest_contract_version != latest_version:
        return _blocked("latest_stable_not_contract_tip", memory=normalized_memory)
    if latest_contract_digest != str(latest_step_verification.get("actual_sha256") or "").strip():
        return _blocked("latest_stable_digest_not_contract_tip", memory=normalized_memory)

    entries = normalized_memory["entries"]
    last_entry = entries[-1] if entries else None
    learned_rules: list[str] = []
    success_count = 0
    failure_count = 0
    for entry in entries:
        if entry["result"] == "success":
            success_count += 1
        else:
            failure_count += 1
        for rule in entry["learning_rules"]:
            if rule not in learned_rules:
                learned_rules.append(rule)

    if last_entry is not None and last_entry["result"] == "failure":
        plan = _blocked(
            f"latest_learning_evidence_failed:{last_entry['evidence_id']}",
            memory=normalized_memory,
        )
        plan["memory_summary"] = {
            "entry_count": len(entries),
            "success_count": success_count,
            "failure_count": failure_count,
            "latest_sequence": last_entry["sequence"],
        }
        plan["fingerprint_sha256"] = _fingerprint(
            {k: v for k, v in plan.items() if k != "fingerprint_sha256"}
        )
        return plan

    numeric = publication_evidence.get("numeric_stable")
    if not isinstance(numeric, Mapping):
        return _blocked("numeric_stable_evidence_missing", memory=normalized_memory)
    numeric_version = str(numeric.get("version") or "").strip()
    candidate_version = _next_minor_version(numeric_version)

    contract_fingerprint = str(publication_evidence.get("fingerprint_sha256") or "").strip()
    latest_digest = str(latest_step_verification.get("actual_sha256") or "").strip()
    memory_fingerprint = _fingerprint(normalized_memory)

    plan: dict[str, Any] = {
        "schema": PLAN_SCHEMA,
        "status": "ready_for_review_only_preparation",
        "candidate": {
            "version": candidate_version,
            "kind": "numeric_stable_candidate",
            "base_numeric_stable_version": numeric_version,
            "base_maintenance_version": latest_version,
            "base_maintenance_sha256": latest_digest,
        },
        "provenance": {
            "publication_contract_fingerprint_sha256": contract_fingerprint,
            "latest_stable_artifact_sha256": latest_digest,
            "learning_memory_fingerprint_sha256": memory_fingerprint,
        },
        "required_gates": [
            "verify_explicit_publication_contract",
            "verify_latest_stable_artifact_checksum",
            "scan_historical_integrity_tests_for_version_pinning",
            "preserve_checksum_bound_historical_files",
            "prepare_manifest_and_tests_without_mutating_history",
            "run_focused_smoke_and_integrity_tests",
            "run_full_repository_ci_on_exact_packaged_head",
            "require_explicit_review_before_promotion",
        ],
        "authority": _authority(),
        "memory_summary": {
            "entry_count": len(entries),
            "success_count": success_count,
            "failure_count": failure_count,
            "latest_sequence": last_entry["sequence"] if last_entry else None,
        },
        "learning_hook": {
            "observed_state": "verified_history_and_bounded_learning_ready",
            "reusable_rules": learned_rules[:12],
            "next_safe_action": "prepare_numeric_successor_manifest_for_review",
        },
    }
    plan["fingerprint_sha256"] = _fingerprint(plan)
    return plan


def inspect_and_plan(
    root: str | Path,
    contract_path: str,
    latest_artifact_path: str,
    latest_checksum_path: str,
    memory_path: str,
) -> dict[str, Any]:
    root_path = Path(root)
    try:
        memory_relative = _safe_relative_path(memory_path)
        memory = _normalize_memory(
            _read_json(root_path, memory_relative, "learning_memory")
        )
    except SafeStepPlannerError as exc:
        return _blocked(str(exc))

    try:
        from zoeos_integration.stable_publication_contract import (
            StablePublicationContractError,
            verify_publication_contract,
        )
        from scripts.verify_stable_artifact import VerificationError, verify

        try:
            publication_evidence = verify_publication_contract(root_path, contract_path)
        except StablePublicationContractError as exc:
            return _blocked(f"publication_contract_rejected:{exc}", memory=memory)

        artifact_relative = _safe_relative_path(latest_artifact_path)
        checksum_relative = _safe_relative_path(latest_checksum_path)
        artifact_bytes = _read_regular_file(root_path, artifact_relative)
        latest_payload = json.loads(artifact_bytes.decode("utf-8"))
        if not isinstance(latest_payload, Mapping):
            return _blocked("latest_stable_artifact_must_be_object", memory=memory)
        try:
            latest_verification = verify(
                root_path / artifact_relative,
                root_path / checksum_relative,
            )
        except (OSError, UnicodeError, VerificationError) as exc:
            return _blocked(f"latest_stable_artifact_rejected:{exc}", memory=memory)
        return build_plan(
            publication_evidence,
            latest_payload,
            latest_verification,
            memory,
        )
    except (ImportError, json.JSONDecodeError, UnicodeDecodeError, SafeStepPlannerError) as exc:
        return _blocked(f"planner_preflight_error:{exc}", memory=memory)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Inspect ZoeOS stable provenance and prepare one review-only next-safe-step plan."
    )
    parser.add_argument("--root", default=".")
    parser.add_argument(
        "--contract",
        default="zoeos_integration/STABLE_PUBLICATION_CONTRACT_V0940P3.json",
    )
    parser.add_argument(
        "--latest-artifact",
        default="releases/v0.94.0-p2/ZoeOS_v0.94.0-p2_stable_step.json",
    )
    parser.add_argument(
        "--latest-checksum",
        default="releases/v0.94.0-p2/SHA256SUMS.txt",
    )
    parser.add_argument(
        "--memory",
        default="zoeos_integration/SAFE_STEP_LEARNING_MEMORY_V0940P3.json",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    plan = inspect_and_plan(
        args.root,
        args.contract,
        args.latest_artifact,
        args.latest_checksum,
        args.memory,
    )
    print(json.dumps(plan, sort_keys=True))
    return 0 if plan.get("status") == "ready_for_review_only_preparation" else 2


if __name__ == "__main__":
    sys.exit(main())
