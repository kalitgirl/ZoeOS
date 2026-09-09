from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any, Mapping
import hashlib
import json
import os
import tempfile

from .next_step_planner import NextStepPlanner, build_planner_evidence

PROPOSAL_SCHEMA = "zoeos.next-step-proposal.v1"
POLICY_SCHEMA = "zoeos.next-step-proposal-policy.v1"
POLICY_FILE = "NEXT_STEP_PROPOSAL_POLICY.json"
COMPONENT_VERSION = "0.30.14"
_AUTHORITY_FIELDS = (
    "may_execute_commands",
    "may_edit_files",
    "may_stage_or_push",
    "may_merge",
    "may_promote",
)
_AUTHORITY = {
    "mode": "advisory_only",
    **{field: False for field in _AUTHORITY_FIELDS},
}


class NextStepProposalError(ValueError):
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


def _load_policy(root: Path) -> tuple[dict[str, Any], str]:
    path = root / POLICY_FILE
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise NextStepProposalError("next_step_proposal_policy_invalid") from exc
    if not isinstance(payload, Mapping):
        raise NextStepProposalError("next_step_proposal_policy_invalid")
    policy = dict(payload)
    if policy.get("schema") != POLICY_SCHEMA:
        raise NextStepProposalError("next_step_proposal_policy_schema_mismatch")
    if str(policy.get("mode") or "") != "advisory_materialization_only":
        raise NextStepProposalError("next_step_proposal_policy_mode_invalid")
    version = str(policy.get("version") or "").strip()
    if not version:
        raise NextStepProposalError("next_step_proposal_policy_version_missing")
    if policy.get("source_evidence_schema") != "zoeos.next-step-planner-evidence.v1":
        raise NextStepProposalError("next_step_proposal_source_schema_mismatch")

    output = str(policy.get("output_file") or "").replace("\\", "/").strip()
    output_path = PurePosixPath(output)
    if (
        not output
        or output_path.is_absolute()
        or len(output_path.parts) != 1
        or output_path.name in ("", ".", "..")
        or output_path.name.startswith(".")
    ):
        raise NextStepProposalError("next_step_proposal_output_must_be_root_local_file")

    authority = policy.get("authority")
    if not isinstance(authority, Mapping):
        raise NextStepProposalError("next_step_proposal_policy_authority_missing")
    if any(authority.get(field) is not False for field in _AUTHORITY_FIELDS):
        raise NextStepProposalError("next_step_proposal_policy_authority_escalation")
    if authority.get("may_write_declared_proposal_artifact") is not True:
        raise NextStepProposalError("next_step_proposal_write_authority_missing")

    return policy, _fingerprint(policy)


def _normalise_state(state: Mapping[str, Any]) -> dict[str, Any]:
    """Keep the materialized state deterministic while preserving planner evidence."""
    return json.loads(json.dumps(dict(state), sort_keys=True, ensure_ascii=False))


def build_next_step_proposal(project_root: str | Path = ".") -> dict[str, Any]:
    """Build a deterministic advisory proposal from current verified planner inputs."""
    root = Path(project_root)
    policy, policy_fingerprint = _load_policy(root)
    planner_result = NextStepPlanner(root).propose()
    planner_evidence = build_planner_evidence(planner_result)

    proposal: dict[str, Any] = {
        "schema": PROPOSAL_SCHEMA,
        "version": "1.0.0",
        "component_version": COMPONENT_VERSION,
        "mode": "advisory_only",
        "source": {
            "planner_evidence_schema": planner_evidence["schema"],
            "planner_evidence_fingerprint_sha256": planner_evidence["fingerprint_sha256"],
            "proposal_policy_version": str(policy["version"]),
            "proposal_policy_fingerprint_sha256": policy_fingerprint,
        },
        "planner_evidence": planner_evidence,
        "state": _normalise_state(planner_result.get("state") or {}),
        "recommended": json.loads(json.dumps(planner_result.get("recommended") or {}, sort_keys=True)),
        "alternatives": json.loads(json.dumps(planner_result.get("alternatives") or [], sort_keys=True)),
        "authority": dict(_AUTHORITY),
    }
    proposal["fingerprint_sha256"] = _fingerprint(proposal)
    return proposal


def verify_next_step_proposal(
    project_root: str | Path = ".",
    proposal: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Recompute planner evidence and reject stale or altered proposal artifacts."""
    root = Path(project_root)
    policy, _ = _load_policy(root)
    if proposal is None:
        output = root / str(policy["output_file"])
        try:
            loaded = json.loads(output.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise NextStepProposalError("next_step_proposal_unreadable") from exc
        if not isinstance(loaded, Mapping):
            raise NextStepProposalError("next_step_proposal_must_be_object")
        proposal = loaded

    supplied = dict(proposal)
    if supplied.get("schema") != PROPOSAL_SCHEMA:
        raise NextStepProposalError("next_step_proposal_schema_mismatch")
    authority = supplied.get("authority")
    if not isinstance(authority, Mapping) or any(
        authority.get(field) is not False for field in _AUTHORITY_FIELDS
    ):
        raise NextStepProposalError("next_step_proposal_authority_escalation")

    claimed = str(supplied.get("fingerprint_sha256") or "")
    material = dict(supplied)
    material.pop("fingerprint_sha256", None)
    actual = _fingerprint(material)
    if claimed != actual:
        raise NextStepProposalError("next_step_proposal_fingerprint_mismatch")

    expected = build_next_step_proposal(root)
    if supplied != expected:
        raise NextStepProposalError("next_step_proposal_source_drift")
    return {
        "ok": True,
        "fingerprint_sha256": claimed,
        "planner_evidence_fingerprint_sha256": expected["planner_evidence"]["fingerprint_sha256"],
        "recommended_proposal_id": expected["recommended"].get("proposal_id"),
        "authority": dict(_AUTHORITY),
    }


def materialize_next_step_proposal(project_root: str | Path = ".") -> dict[str, Any]:
    """Atomically replace only the policy-declared root proposal artifact."""
    root = Path(project_root)
    policy, _ = _load_policy(root)
    output = root / str(policy["output_file"])
    root_resolved = root.resolve()
    output_resolved = output.resolve(strict=False)
    try:
        output_resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise NextStepProposalError("next_step_proposal_output_escapes_root") from exc
    if output_resolved.parent != root_resolved:
        raise NextStepProposalError("next_step_proposal_output_must_be_root_local_file")

    proposal = build_next_step_proposal(root)
    text = json.dumps(proposal, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=root_resolved,
            prefix=".next-step-proposal-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
            temp_path = Path(handle.name)
        os.replace(temp_path, output_resolved)
        temp_path = None
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink()
            except OSError:
                pass

    verification = verify_next_step_proposal(root, proposal)
    return {
        "output_file": output_resolved.relative_to(root_resolved).as_posix(),
        "proposal": proposal,
        "verification": verification,
        "authority": dict(_AUTHORITY),
    }
