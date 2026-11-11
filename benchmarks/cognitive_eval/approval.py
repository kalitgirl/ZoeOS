"""Offline validation of the existing 28-request Cognitive evaluation approval."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any


APPROVED_FIELDS = {
    "schema_version": 1,
    "approved_by_user_in_chat": True,
    "suite_id": "zoeos-cognitive-chat-v1",
    "profiles": ["luna_low", "sol_medium"],
    "requests_per_profile": 14,
    "total_expected_requests": 28,
    "automatic_winner_selection": False,
}

# These bytes belong to the original approved 14-task, two-profile comparison.
# Updating the request's Git pin must not silently expand that approval.
APPROVED_INPUT_SHA256 = {
    "tasks": "7c3a2475796d6942dd1ff45692c135b7279a05bad5da206f0d9e445a0c3f23d6",
    "profiles": "e2e74ab7bded0457fe303f2f1ea5f902d38934c7ebfda94c8dd46078551d7854",
}
# Approval data is the only file allowed to change after the runtime is pinned.
# All executable code, package initializers, configuration and file modes bind.
APPROVAL_REGISTRY = "benchmarks/cognitive_eval/run_approvals.json"



class ApprovalError(ValueError):
    pass


def _commit_sha(value: Any) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-fA-F]{40}", value) is None:
        raise ApprovalError("approval_base_commit_full_sha_required")
    return value.lower()


def execution_fingerprints(root: Path, commit: str | None = None) -> dict[str, str]:
    """Fingerprint the complete tracked tree, not a hand-maintained import list."""
    ref = _commit_sha(commit) if commit is not None else "HEAD"
    try:
        entries = subprocess.run(
            ["git", "ls-tree", "-rz", "--full-tree", ref], cwd=root,
            check=True, capture_output=True,
        ).stdout.split(b"\0")
        result = {}
        for entry in filter(None, entries):
            metadata, raw_name = entry.split(b"\t", 1)
            mode, kind, oid = metadata.decode("ascii").split()
            name = raw_name.decode("utf-8")
            if name == APPROVAL_REGISTRY:
                continue
            if kind != "blob":
                raise ApprovalError("approval_submodules_not_supported")
            if commit is None:
                path = root / name
                # Hash the actual checkout, including symlink targets and modes.
                if path.is_symlink():
                    content = os.fsencode(os.readlink(path))
                    mode = "120000"
                else:
                    content = path.read_bytes()
                    mode = "100755" if path.stat().st_mode & 0o111 else "100644"
                oid = hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
            result[name] = hashlib.sha256((mode + " " + oid).encode()).hexdigest()
        return result
    except (OSError, ValueError, UnicodeError, subprocess.CalledProcessError) as exc:
        raise ApprovalError("approval_execution_snapshot_unavailable") from exc


def validate_run_approval(registry: Any, event: Any, env: Any) -> dict[str, Any]:
    """A trusted record authorizes exactly one immutable GitHub run attempt."""
    if env.get("GITHUB_EVENT_NAME") != "pull_request_target":
        raise ApprovalError("paid_eval_actions_requires_pull_request_target")
    if not isinstance(registry, dict) or type(registry.get("schema_version")) is not int or registry.get("schema_version") != 1 or not isinstance(registry.get("approvals"), list):
        raise ApprovalError("approval_registry_invalid")
    try:
        pr = event["pull_request"]
        identity = {
            "repository": env["GITHUB_REPOSITORY"],
            "pr_number": event["number"],
            "head_sha": pr["head"]["sha"],
            "run_id": env["GITHUB_RUN_ID"],
            "run_attempt": env["GITHUB_RUN_ATTEMPT"],
        }
        if (event.get("action") != "opened" or pr["head"]["repo"]["full_name"] != identity["repository"]
                or pr["base"]["repo"]["full_name"] != identity["repository"]
                or pr["base"]["ref"] != "main"
                or type(identity["pr_number"]) is not int or identity["pr_number"] < 1
                or not isinstance(identity["head_sha"], str)
                or re.fullmatch(r"[0-9a-f]{40}", identity["head_sha"]) is None
                or any(not isinstance(identity[key], str) or re.fullmatch(r"[1-9][0-9]*", identity[key]) is None
                       for key in ("run_id", "run_attempt"))):
            raise ApprovalError("approval_run_identity_invalid")
    except (KeyError, TypeError, AttributeError) as exc:
        raise ApprovalError("approval_run_identity_invalid") from exc
    matches = [record for record in registry["approvals"] if isinstance(record, dict)
               and all(type(record.get(key)) is type(value) and record.get(key) == value
                       for key, value in identity.items())]
    if len(matches) != 1:
        raise ApprovalError("approval_run_not_authorized")
    record = dict(matches[0])
    record["request_pin"] = _commit_sha(record.get("request_pin"))
    return record


def actions_approval() -> dict[str, Any]:
    try:
        root = Path(__file__).resolve().parents[2]
        registry = json.loads((root / APPROVAL_REGISTRY).read_bytes())
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        return validate_run_approval(registry, event, os.environ)
    except (OSError, ValueError, KeyError) as exc:
        if isinstance(exc, ApprovalError):
            raise
        raise ApprovalError("approval_run_context_unavailable") from exc


def validate_pricing_verification(
    profiles_content: bytes, proof: Any, *, today: date | None = None,
) -> dict[str, Any]:
    """Require a same-day, matching official pricing check before paid requests."""
    current_date = today or datetime.now(timezone.utc).date()
    if not isinstance(proof, dict) or type(proof.get("schema_version")) is not int or proof["schema_version"] != 1:
        raise ApprovalError("pricing_verification_invalid")
    if proof.get("verified_date") != current_date.isoformat():
        raise ApprovalError("pricing_verification_not_current")
    if proof.get("profiles_sha256") != hashlib.sha256(profiles_content).hexdigest():
        raise ApprovalError("pricing_verification_profiles_changed")
    if proof.get("source") != "https://developers.openai.com/api/docs/pricing" or not isinstance(proof.get("source_content_sha256"), str) or re.fullmatch(r"[0-9a-f]{64}", proof["source_content_sha256"]) is None:
        raise ApprovalError("pricing_verification_source_invalid")
    profiles = json.loads(profiles_content)
    basis = profiles.get("pricing_basis", {})
    if any(proof.get(field) != basis.get(field) for field in ("processing", "context_band", "units")):
        raise ApprovalError("pricing_verification_basis_mismatch")
    if not isinstance(proof.get("rates"), dict) or any(
        proof["rates"].get(profile["model"]) != profile["pricing"]
        for profile in profiles["profiles"]
    ):
        raise ApprovalError("pricing_verification_rates_mismatch")
    return dict(proof)


def validate_request_fields(request: Any) -> str:
    if not isinstance(request, dict):
        raise ApprovalError("approval_request_object_required")
    for field, expected in APPROVED_FIELDS.items():
        value = request.get(field)
        if type(value) is not type(expected) or value != expected:
            raise ApprovalError("approval_request_mismatch:" + field)
    pins = [_commit_sha(request[field]) for field in ("workflow_base_commit", "trusted_main_commit") if field in request]
    if not pins:
        raise ApprovalError("approval_base_commit_full_sha_required")
    if len(set(pins)) != 1:
        raise ApprovalError("approval_base_commit_conflict")
    return pins[0]


def validate_request(
    request: Any,
    suite_content: bytes,
    profiles_content: bytes,
    approved_suite_content: bytes,
    approved_profiles_content: bytes,
    *, execution_sha256: dict[str, str] | None = None,
    approved_execution_sha256: dict[str, str | None] | None = None,
    runtime_commit: str | None = None,
) -> dict[str, Any]:
    base_commit = validate_request_fields(request)
    if suite_content != approved_suite_content or profiles_content != approved_profiles_content:
        raise ApprovalError("approval_benchmark_inputs_changed")
    try:
        suite = json.loads(suite_content)
        profiles = json.loads(profiles_content)
    except (ValueError, UnicodeError) as exc:
        raise ApprovalError("approval_benchmark_inputs_invalid_json") from exc
    if not isinstance(suite, dict) or suite.get("suite_id") != request["suite_id"]:
        raise ApprovalError("approval_suite_mismatch")
    tasks = suite.get("tasks")
    if not isinstance(tasks, list) or len(tasks) != request["requests_per_profile"]:
        raise ApprovalError("approval_request_count_mismatch")
    if not isinstance(profiles, dict) or not isinstance(profiles.get("profiles"), list):
        raise ApprovalError("approval_profiles_invalid")
    profile_ids = [profile.get("id") for profile in profiles["profiles"] if isinstance(profile, dict)]
    if any(profile_ids.count(profile_id) != 1 for profile_id in request["profiles"]):
        raise ApprovalError("approval_profiles_mismatch")
    if len(tasks) * len(request["profiles"]) != request["total_expected_requests"]:
        raise ApprovalError("approval_total_request_count_mismatch")
    input_sha256 = {
        "tasks": hashlib.sha256(suite_content).hexdigest(),
        "profiles": hashlib.sha256(profiles_content).hexdigest(),
    }
    if input_sha256 != APPROVED_INPUT_SHA256:
        raise ApprovalError("approval_original_inputs_changed")
    if execution_sha256 is None or approved_execution_sha256 is None or runtime_commit is None:
        raise ApprovalError("approval_execution_provenance_required")
    if not approved_execution_sha256 or any(
        not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None
        for value in approved_execution_sha256.values()
    ):
        raise ApprovalError("approval_pinned_execution_snapshot_invalid")
    if execution_sha256 != approved_execution_sha256:
        raise ApprovalError("approval_unreviewed_execution_changed")
    runtime_commit = _commit_sha(runtime_commit)
    return {
        "ok": True,
        "suite_id": request["suite_id"],
        "profiles": request["profiles"],
        "requests_per_profile": len(tasks),
        "total_expected_requests": request["total_expected_requests"],
        "workflow_base_commit": base_commit,
        "request_pin": base_commit,
        "actual_checkout_sha": runtime_commit,
        "input_sha256": input_sha256,
        "execution_sha256": execution_sha256,
        "approved_execution_sha256": approved_execution_sha256,
        "execution_matches_request_pin": execution_sha256 == approved_execution_sha256,
        "execution_changes_from_pin": [],
        "configured_pricing_verified_date": profiles.get("pricing_basis", {}).get("verified_date"),
        "network_used": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--base-only", action="store_true", help="print the validated base SHA for the Git ancestry check")
    mode.add_argument("--snapshot-execution", action="store_true", help="hash execution files from the approved Git pin")
    parser.add_argument("--approved-suite", type=Path)
    parser.add_argument("--approved-profiles", type=Path)
    parser.add_argument("--approved-execution", type=Path)
    parser.add_argument("--runtime-commit")
    parser.add_argument("--provenance-out", type=Path)
    args = parser.parse_args(argv)
    directory = Path(__file__).resolve().parent
    try:
        request = json.loads(args.request.read_bytes())
        base_commit = validate_request_fields(request)
        if args.base_only:
            print(base_commit)
            return 0
        if args.snapshot_execution:
            print(json.dumps(execution_fingerprints(directory.parents[1], base_commit), sort_keys=True))
            return 0
        if args.approved_suite is None or args.approved_profiles is None:
            raise ApprovalError("approval_snapshots_required")
        if args.approved_execution is None or args.runtime_commit is None:
            raise ApprovalError("approval_execution_provenance_required")
        observed_commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=directory.parents[1],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        if _commit_sha(args.runtime_commit) != _commit_sha(observed_commit):
            raise ApprovalError("approval_runtime_commit_mismatch")
        run_approval = actions_approval() if os.getenv("GITHUB_ACTIONS") == "true" else None
        if run_approval is not None and run_approval["request_pin"] != base_commit:
            raise ApprovalError("approval_run_pin_mismatch")
        result = validate_request(
            request,
            (directory / "tasks.json").read_bytes(),
            (directory / "profiles.json").read_bytes(),
            args.approved_suite.read_bytes(),
            args.approved_profiles.read_bytes(),
            execution_sha256=execution_fingerprints(directory.parents[1]),
            approved_execution_sha256=json.loads(args.approved_execution.read_bytes()),
            runtime_commit=observed_commit,
        )
        if run_approval is not None:
            result["run_approval"] = run_approval
    except ApprovalError as exc:
        result = {"ok": False, "error": str(exc)}
    except (OSError, ValueError, UnicodeError, subprocess.CalledProcessError):
        result = {"ok": False, "error": "approval_input_unavailable_or_invalid_json"}
    print(json.dumps(result, sort_keys=True))
    if result["ok"] and args.provenance_out is not None:
        args.provenance_out.parent.mkdir(parents=True, exist_ok=True)
        args.provenance_out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
