from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping
import hashlib
import json
import re

RECEIPT_SCHEMA = "zoeos.release-validation-receipt.v1"
VERIFICATION_SCHEMA = "zoeos.release-validation-receipt-verification.v1"
POLICY_SCHEMA = "zoeos.release-validation-receipt-policy.v1"
_SHA_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")


class ReleaseValidationReceiptError(ValueError):
    pass


def _canonical(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _fingerprint(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload)).hexdigest()


def _normalize_sha(value: Any) -> str:
    sha = str(value or "").strip().lower()
    if not _SHA_RE.fullmatch(sha):
        raise ReleaseValidationReceiptError("candidate_head_sha_invalid")
    return sha


def _load_policy(project_root: str | Path, policy_path: str = "RELEASE_VALIDATION_RECEIPT_POLICY.json") -> dict[str, Any]:
    path = Path(project_root) / policy_path
    try:
        policy = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ReleaseValidationReceiptError("release_validation_receipt_policy_missing") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ReleaseValidationReceiptError("release_validation_receipt_policy_unreadable") from exc
    if not isinstance(policy, Mapping):
        raise ReleaseValidationReceiptError("release_validation_receipt_policy_must_be_object")
    if policy.get("schema") != POLICY_SCHEMA:
        raise ReleaseValidationReceiptError("release_validation_receipt_policy_schema_mismatch")
    if policy.get("mode") != "advisory_evidence_only":
        raise ReleaseValidationReceiptError("release_validation_receipt_policy_mode_invalid")
    allowed = policy.get("allowed_workflows")
    if not isinstance(allowed, list) or not allowed or any(not isinstance(item, str) or not item.strip() for item in allowed):
        raise ReleaseValidationReceiptError("release_validation_receipt_allowed_workflows_invalid")
    authority = policy.get("authority") or {}
    for field in ("may_execute_commands", "may_edit_files", "may_stage_or_push", "may_merge", "may_promote"):
        if authority.get(field) is not False:
            raise ReleaseValidationReceiptError(f"release_validation_receipt_policy_authority_escalated:{field}")
    return dict(policy)


def build_release_validation_receipt(
    project_root: str | Path,
    *,
    repository: str,
    workflow_name: str,
    run_id: int,
    run_number: int,
    candidate_head_sha: str,
    status: str,
    conclusion: str,
    event: str = "pull_request",
    policy_path: str = "RELEASE_VALIDATION_RECEIPT_POLICY.json",
) -> dict[str, Any]:
    """Create deterministic evidence for a trusted completed implementation validation.

    Callers must supply workflow result fields obtained from their trusted CI
    integration. This module performs inspection and evidence construction only;
    it does not query CI, execute commands, mutate the repository, or promote a
    release.
    """
    policy = _load_policy(project_root, policy_path)
    repository = str(repository or "").strip()
    workflow_name = str(workflow_name or "").strip()
    event = str(event or "").strip()
    status = str(status or "").strip().lower()
    conclusion = str(conclusion or "").strip().lower()
    head_sha = _normalize_sha(candidate_head_sha)

    if not repository or "/" not in repository:
        raise ReleaseValidationReceiptError("repository_identity_invalid")
    if workflow_name not in policy["allowed_workflows"]:
        raise ReleaseValidationReceiptError("workflow_not_allowed_by_receipt_policy")
    if int(run_id) <= 0 or int(run_number) <= 0:
        raise ReleaseValidationReceiptError("workflow_run_identity_invalid")
    if status != str(policy.get("required_status") or "completed").lower():
        raise ReleaseValidationReceiptError("workflow_validation_not_completed")
    if conclusion != str(policy.get("required_conclusion") or "success").lower():
        raise ReleaseValidationReceiptError("workflow_validation_not_successful")

    receipt: dict[str, Any] = {
        "schema": RECEIPT_SCHEMA,
        "policy_version": str(policy.get("version") or ""),
        "repository": repository,
        "workflow_name": workflow_name,
        "workflow_run_id": int(run_id),
        "workflow_run_number": int(run_number),
        "event": event,
        "candidate_head_sha": head_sha,
        "status": status,
        "conclusion": conclusion,
        "validated_successfully": True,
        "authority": {
            "mode": "advisory_evidence_only",
            "may_execute_commands": False,
            "may_edit_files": False,
            "may_stage_or_push": False,
            "may_merge": False,
            "may_promote": False,
        },
    }
    receipt["fingerprint_sha256"] = _fingerprint(receipt)
    return receipt


def verify_release_validation_receipt(
    project_root: str | Path,
    receipt: Mapping[str, Any],
    *,
    expected_candidate_head_sha: str,
    expected_repository: str | None = None,
    expected_workflow_name: str | None = None,
    policy_path: str = "RELEASE_VALIDATION_RECEIPT_POLICY.json",
) -> dict[str, Any]:
    """Revalidate receipt integrity and exact candidate binding before packaging."""
    policy = _load_policy(project_root, policy_path)
    expected_head = _normalize_sha(expected_candidate_head_sha)
    blockers: list[str] = []

    if not isinstance(receipt, Mapping):
        blockers.append("receipt_must_be_object")
        receipt = {}
    material = dict(receipt)
    supplied_fingerprint = str(material.pop("fingerprint_sha256", "")).strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", supplied_fingerprint):
        blockers.append("receipt_fingerprint_missing_or_invalid")
    elif _fingerprint(material) != supplied_fingerprint:
        blockers.append("receipt_fingerprint_mismatch")

    if receipt.get("schema") != RECEIPT_SCHEMA:
        blockers.append("receipt_schema_mismatch")
    if str(receipt.get("policy_version") or "") != str(policy.get("version") or ""):
        blockers.append("receipt_policy_version_mismatch")
    if str(receipt.get("candidate_head_sha") or "").lower() != expected_head:
        blockers.append("receipt_candidate_head_mismatch")
    if expected_repository is not None and str(receipt.get("repository") or "") != str(expected_repository):
        blockers.append("receipt_repository_mismatch")
    workflow_name = str(receipt.get("workflow_name") or "")
    if workflow_name not in policy["allowed_workflows"]:
        blockers.append("receipt_workflow_not_allowed")
    if expected_workflow_name is not None and workflow_name != str(expected_workflow_name):
        blockers.append("receipt_workflow_mismatch")
    try:
        if int(receipt.get("workflow_run_id") or 0) <= 0 or int(receipt.get("workflow_run_number") or 0) <= 0:
            blockers.append("receipt_workflow_run_identity_invalid")
    except (TypeError, ValueError):
        blockers.append("receipt_workflow_run_identity_invalid")
    if str(receipt.get("status") or "").lower() != str(policy.get("required_status") or "completed").lower():
        blockers.append("receipt_status_not_completed")
    if str(receipt.get("conclusion") or "").lower() != str(policy.get("required_conclusion") or "success").lower():
        blockers.append("receipt_conclusion_not_success")
    if receipt.get("validated_successfully") is not True:
        blockers.append("receipt_success_flag_false")

    authority = receipt.get("authority") or {}
    if authority.get("mode") != "advisory_evidence_only":
        blockers.append("receipt_authority_mode_invalid")
    for field in ("may_execute_commands", "may_edit_files", "may_stage_or_push", "may_merge", "may_promote"):
        if authority.get(field) is not False:
            blockers.append(f"receipt_authority_escalated:{field}")

    result: dict[str, Any] = {
        "schema": VERIFICATION_SCHEMA,
        "valid_for_stable_packaging": not blockers,
        "expected_candidate_head_sha": expected_head,
        "receipt_candidate_head_sha": receipt.get("candidate_head_sha"),
        "receipt_fingerprint_sha256": supplied_fingerprint or None,
        "blockers": sorted(set(blockers)),
        "authority": {
            "mode": "inspection_only",
            "may_execute_commands": False,
            "may_edit_files": False,
            "may_stage_or_push": False,
            "may_merge": False,
            "may_promote": False,
        },
    }
    result["fingerprint_sha256"] = _fingerprint(result)
    return result


def verify_release_validation_receipt_file(
    project_root: str | Path,
    receipt_path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    path = Path(project_root) / receipt_path
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ReleaseValidationReceiptError("release_validation_receipt_missing") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ReleaseValidationReceiptError("release_validation_receipt_unreadable") from exc
    return verify_release_validation_receipt(project_root, receipt, **kwargs)
