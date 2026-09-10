"""Compose existing ZoeOS development checks into a read-only, resumable handoff.

This module selects no shell commands, imports no proposed code, writes no files,
and grants no authority. A trusted caller supplies the repository commit and the
proposed scope. Test paths are derived from the current change-impact policy.
A package is a dry-run decision, not proof that tests or edits have happened.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Sequence

from .change_impact import evaluate_change_impact, load_change_impact_policy
from .change_impact_seal import build_change_impact_seal
from .change_plan import ChangePlan, ChangePlanValidator
from .next_step_proposal import build_next_step_proposal, verify_next_step_proposal
from .project_state_snapshot import ProjectStateSnapshot
from .self_build_handoff_freshness import verify_self_build_handoff_freshness
from .self_build_handoff_seal import seal_self_build_handoff
from .self_build_readiness import build_self_build_readiness
from .self_build_readiness_verifier import verify_self_build_readiness
from .self_change_preflight import SelfChangePreflight

SCHEMA = "zoeos.safe-step-package.v1"
VERIFICATION_SCHEMA = "zoeos.safe-step-verification.v1"
POLICY_FILE = "SAFE_STEP_ORCHESTRATOR_POLICY.json"
AUTHORITY = {
    "mode": "advisory_only", "may_execute_commands": False,
    "may_edit_files": False, "may_stage_or_push": False,
    "may_merge": False, "may_promote": False,
}
# Read only data belonging to the existing trusted control plane.
CONTROL_FILES = (
    POLICY_FILE, "SELF_INSPECTION_MANIFEST.json", "ZOEOS_SYSTEM_MANIFEST.json",
    "SNAPSHOT_CHANGE_GUARD_POLICY.json", "CHANGE_PLAN_POLICY.json",
    "CHANGE_IMPACT_POLICY.json", "NEXT_STEP_PROPOSAL_POLICY.json",
    "NEXT_STEP_CAPABILITY_BACKLOG.json", "ZOE_AUTONOMY_CHARTER.json",
)
SHA40 = re.compile(r"^[0-9a-f]{40}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")


class SafeStepError(ValueError):
    """A malformed or unsafe handoff input; never an executable recovery request."""


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def _seal(value: dict[str, Any]) -> dict[str, Any]:
    # JSON normalisation avoids tuple/list mismatches after persistence.
    result = json.loads(canonical(value))
    result["fingerprint_sha256"] = hashlib.sha256(canonical(result)).hexdigest()
    return result


def _reject_duplicates(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise SafeStepError("duplicate_json_key")
        out[key] = value
    return out


def safe_path(root: Path, raw: str, *, must_exist: bool = False) -> Path:
    """Reject absolute, ambiguous, secret and linked paths before reading bytes."""
    if not isinstance(raw, str) or not raw or raw != raw.strip():
        raise SafeStepError("invalid_relative_path")
    if any(ord(c) < 32 for c in raw) or any(c in raw for c in "\\:*?[]"):
        raise SafeStepError("invalid_relative_path")
    rel = PurePosixPath(raw)
    if rel.is_absolute() or any(p in ("", ".", "..") for p in raw.split("/")):
        raise SafeStepError("path_escape_or_ambiguity")
    if any(p.startswith(".") for p in rel.parts):
        raise SafeStepError("hidden_path_not_inspectable")
    if any(s in raw.lower() for s in ("credential", "secret")) or rel.suffix.lower() in (".pem", ".key"):
        raise SafeStepError("sensitive_path_not_inspectable")
    path = root
    for part in rel.parts:
        path = path / part
        if path.is_symlink():
            raise SafeStepError("symlink_path_rejected")
    try:
        path.resolve().relative_to(root)
    except (ValueError, RuntimeError) as exc:
        raise SafeStepError("path_escape") from exc
    if path.exists() and not path.is_file():
        raise SafeStepError("path_not_regular_file")
    if must_exist and not path.is_file():
        raise SafeStepError("required_file_missing:" + raw)
    return path


def _paths(values: Sequence[str], *, nonempty: bool = False) -> list[str]:
    if not isinstance(values, (list, tuple)) or not all(isinstance(x, str) for x in values):
        raise SafeStepError("paths_must_be_string_list")
    if len(values) > 128 or (nonempty and not values):
        raise SafeStepError("scope_required_or_too_large")
    return sorted(set(values))


def _read(root: Path, name: str) -> dict[str, Any]:
    path = safe_path(root, name, must_exist=True)
    if path.stat().st_size > 2_000_000:
        raise SafeStepError("control_file_too_large")
    result = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_reject_duplicates)
    if not isinstance(result, dict):
        raise SafeStepError("control_file_must_be_object:" + name)
    return result


def _policy(root: Path) -> dict[str, Any]:
    policy = _read(root, POLICY_FILE)
    if policy.get("schema") != "zoeos.safe-step-policy.v1" or policy.get("mode") != "dry_run_only":
        raise SafeStepError("orchestrator_policy_contract_invalid")
    if (policy.get("authority") != AUTHORITY or any(
        policy["authority"].get(field) is not False for field in AUTHORITY if field != "mode"
    )):
        raise SafeStepError("orchestrator_authority_escalation")
    limit = policy.get("max_touched_files")
    if type(limit) is not int or not 1 <= limit <= 12:
        raise SafeStepError("orchestrator_scope_limit_invalid")
    if policy.get("derive_impact_tests") is not True or policy.get("revalidate_before_use") is not True:
        raise SafeStepError("orchestrator_checks_cannot_be_disabled")
    return policy


def prepare_safe_step(
    project_root: str | Path,
    *,
    repository_commit_sha: str,
    touched_files: Sequence[str],
    additional_tests: Sequence[str] = (),
    proposal: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Prepare one complete dry-run package, automatically selecting impact tests.

    Scope is explicit trusted-workflow input, NOT inferred from a model's prose.
    Missing future source files are allowed; tests must already exist. Unknown
    scope/failed checks are blocked, not silently downgraded to an executable plan.
    The caller must prevent concurrent workspace writes while preparing/verifying.
    """
    root = Path(project_root).resolve(strict=True)
    if not isinstance(repository_commit_sha, str) or not SHA40.fullmatch(repository_commit_sha):
        raise SafeStepError("repository_commit_sha_must_be_40_lower_hex")
    files = _paths(touched_files, nonempty=True)
    extra = _paths(additional_tests)
    policy = _policy(root)
    if len(files) > policy["max_touched_files"]:
        raise SafeStepError("excessive_scope")
    for name in [*files, *extra, *CONTROL_FILES]:
        safe_path(root, name)
    inspection = _read(root, "SELF_INSPECTION_MANIFEST.json")
    # The inherited drift scanner reads every Python test; vet that read scope too.
    for test_path in (root / "tests").rglob("*"):
        if test_path.is_symlink():
            raise SafeStepError("symlink_in_test_scan_scope")
        if test_path.is_file() and test_path.suffix == ".py":
            safe_path(root, test_path.relative_to(root).as_posix(), must_exist=True)
    controls = _paths(inspection.get("inspect_before_change", []), nonempty=True)
    for name in controls:
        safe_path(root, name)
    # Validate the data paths followed by the existing planner before invoking it.
    for name in ("DEVELOPMENT_LEDGER.jsonl", "EXECUTION_LEARNING.jsonl", "PREFLIGHT_LEARNING.jsonl"):
        safe_path(root, name)
    system = _read(root, "ZOEOS_SYSTEM_MANIFEST.json")
    guard_policy = _read(root, "SNAPSHOT_CHANGE_GUARD_POLICY.json")
    system_version = system.get("version")
    if not isinstance(system_version, str) or not system_version:
        raise SafeStepError("system_version_missing")

    impact_policy = load_change_impact_policy(safe_path(root, "CHANGE_IMPACT_POLICY.json", must_exist=True))
    impact = evaluate_change_impact(impact_policy, files, extra)
    tests = sorted(set(extra) | set(impact["required_tests"]))
    # Missing test source is not equivalent to passing a future test.
    for name in tests:
        safe_path(root, name, must_exist=True)
    guard_checks = _paths(guard_policy.get("required_tests", []))
    inputs = {"touched_files": files, "additional_tests": extra}
    blockers: list[str] = []
    evidence: dict[str, Any] = {}

    # A single snapshot covers code, tests and control policy; preflight's own
    # snapshot below continues to enforce its original contract independently.
    scope = sorted(set([*controls, *CONTROL_FILES, *files, *tests]))
    before = ProjectStateSnapshot(root).capture(scope, system_version=system_version)
    evidence["source_snapshot"] = before
    live_proposal = build_next_step_proposal(root)
    if proposal is not None:
        verify_next_step_proposal(root, proposal)
        live_proposal = json.loads(canonical(proposal))
    evidence["proposal"] = live_proposal
    evidence["proposal_verification"] = verify_next_step_proposal(root, live_proposal)
    recommended = live_proposal["recommended"]
    if recommended.get("executable") is not False:
        blockers.append("proposal_not_advisory")
    blockers.extend("proposal_blocked:" + str(x) for x in recommended.get("blocked_by", []))
    for name in _paths(recommended.get("required_inputs", [])):
        if not safe_path(root, name).is_file():
            blockers.append("missing_proposal_input:" + name)

    readiness = build_self_build_readiness(root, system_version=system_version,
                                          baseline_commit_sha=repository_commit_sha)
    evidence["readiness"] = readiness
    blockers.extend("readiness:" + x for x in readiness["blockers"])
    if readiness["next_step_planner_evidence"] != live_proposal["planner_evidence"]:
        blockers.append("proposal_readiness_planner_mismatch")
    if readiness["recommended_next_step"] != recommended:
        blockers.append("proposal_readiness_recommendation_mismatch")
    for kind in ("execution", "preflight"):
        if readiness["planner_state"].get(kind + "_learning_status") == "corrupt":
            blockers.append(kind + "_learning_corrupt")
    verified = verify_self_build_readiness(root, readiness, expected_baseline_commit_sha=repository_commit_sha)
    evidence["readiness_verification"] = verified
    blockers.extend("readiness_verification:" + x for x in verified["blockers"])
    sealed = seal_self_build_handoff(readiness, verified, expected_baseline_commit_sha=repository_commit_sha)
    evidence["handoff_seal"] = sealed
    fresh = verify_self_build_handoff_freshness(
        sealed, current_commit_sha=repository_commit_sha,
        expected_handoff_fingerprint_sha256=sealed["fingerprint_sha256"],
    )
    evidence["handoff_freshness"] = fresh
    blockers.extend("handoff:" + x for x in fresh["blockers"])

    plan = ChangePlan(title=recommended["title"], touched_files=files, required_tests=tests,
                      reason=recommended["reason"], success_condition=recommended["success_condition"])
    decision = ChangePlanValidator.from_project(root).validate(plan)
    evidence["change_plan_decision"] = decision.to_dict()
    blockers.extend("change_plan:" + x for x in decision.errors)
    impact = evaluate_change_impact(impact_policy, files, tests)
    evidence["change_impact"] = impact
    if not impact["valid"]:
        blockers.append("change_impact_invalid")
    else:
        evidence["change_impact_seal"] = build_change_impact_seal(root, touched_files=files, declared_tests=tests)

    # Preserve generic legacy guard checks (smoke/compile) AND the actual test
    # paths selected by project-aware impact validation; neither replaces the other.
    preflight_inspection = {**inspection, "inspect_before_change": sorted(set(controls + tests + list(CONTROL_FILES)))}
    preflight = SelfChangePreflight(root, preflight_inspection, guard_policy)
    bundle = preflight.prepare(recommended, touched_files=files,
                               required_tests=sorted(set(tests + guard_checks)), system_version=system_version)
    evidence["preflight"] = bundle
    blockers.extend("preflight:" + x for x in bundle["report"]["reasons"])
    recheck = preflight.revalidate(bundle)
    evidence["preflight_revalidation"] = recheck
    blockers.extend("preflight_revalidation:" + x for x in recheck["reasons"])
    if not ProjectStateSnapshot(root).compare(before).ok:
        blockers.append("workspace_changed_during_preparation")

    return _seal({
        "schema": SCHEMA, "mode": "dry_run_only", "system_version": system_version,
        "repository_commit_sha": repository_commit_sha,
        "scope_source": "explicit_trusted_workflow_input", "inputs": inputs,
        "policy_fingerprint_sha256": hashlib.sha256(canonical(policy)).hexdigest(),
        "proposal_id": recommended["proposal_id"], "change_plan": plan.to_dict(),
        "validation_plan": {"test_paths": tests, "required_guard_checks": guard_checks,
                            "tests_executed": False},
        "success_criteria": [recommended["success_condition"], "Every declared test passes on the changed candidate."],
        "rollback_plan": {"automatic": False, "baseline_commit_sha": repository_commit_sha,
                          "instruction": "Discard only the isolated candidate workspace; preserve the verified baseline and user files."},
        "evidence": evidence, "prepared_for_trusted_review": not blockers,
        "blockers": sorted(set(blockers)), "edits_applied": False,
        "authority": AUTHORITY,
    })


def verify_safe_step_package(
    project_root: str | Path, package: Mapping[str, Any], *,
    current_repository_commit_sha: str, expected_fingerprint_sha256: str,
) -> dict[str, Any]:
    """Rebuild ALL evidence, with an independently retained fingerprint and HEAD.

    Hashes detect drift; they are not signatures or a substitute for a trusted
    expected fingerprint. Never accept an expected fingerprint from the package
    being verified. Caller retains it at preparation/approval time.
    """
    if not isinstance(package, Mapping):
        raise SafeStepError("package_must_be_object")
    if not isinstance(expected_fingerprint_sha256, str) or not SHA256.fullmatch(expected_fingerprint_sha256):
        raise SafeStepError("trusted_expected_fingerprint_required")
    if not isinstance(current_repository_commit_sha, str) or not SHA40.fullmatch(current_repository_commit_sha):
        raise SafeStepError("current_repository_commit_sha_invalid")
    supplied = json.loads(canonical(package))
    claimed = supplied.pop("fingerprint_sha256", None)
    actual = hashlib.sha256(canonical(supplied)).hexdigest()
    blockers = []
    if claimed != actual or claimed != expected_fingerprint_sha256:
        blockers.append("package_integrity_or_expected_fingerprint_mismatch")
    if supplied.get("schema") != SCHEMA or supplied.get("mode") != "dry_run_only":
        blockers.append("package_schema_or_mode_mismatch")
    if supplied.get("authority") != AUTHORITY or supplied.get("edits_applied") is not False:
        blockers.append("package_authority_or_execution_claim_invalid")
    if supplied.get("prepared_for_trusted_review") is not True or supplied.get("blockers") != []:
        blockers.append("package_was_not_prepared")
    if supplied.get("repository_commit_sha") != current_repository_commit_sha:
        blockers.append("repository_commit_drift")
    current = None
    if not blockers:
        try:
            inputs = supplied["inputs"]
            current = prepare_safe_step(project_root, repository_commit_sha=current_repository_commit_sha,
                                        touched_files=inputs["touched_files"], additional_tests=inputs["additional_tests"])
        except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
            blockers.append("current_evidence_unavailable:" + type(exc).__name__)
        else:
            if current["fingerprint_sha256"] != expected_fingerprint_sha256 or current != dict(package):
                blockers.append("current_evidence_drift")
            if not current["prepared_for_trusted_review"]:
                blockers.append("current_preflight_blocked")
    return _seal({"schema": VERIFICATION_SCHEMA, "ok": not blockers,
                  "package_fingerprint_sha256": claimed,
                  "current_repository_commit_sha": current_repository_commit_sha,
                  "blockers": sorted(set(blockers)), "tests_executed": False,
                  "authority": AUTHORITY})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    parser.add_argument("--commit", required=True)
    parser.add_argument("--touched", nargs="+", required=True)
    parser.add_argument("--test", action="append", default=[])
    args = parser.parse_args()
    try:
        result = prepare_safe_step(args.root, repository_commit_sha=args.commit,
                                   touched_files=args.touched, additional_tests=args.test)
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc), "authority": AUTHORITY}))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["prepared_for_trusted_review"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
