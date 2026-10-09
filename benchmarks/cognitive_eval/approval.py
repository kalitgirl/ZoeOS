"""Offline validation of the existing 28-request Cognitive evaluation approval."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import hashlib
import json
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
EXECUTION_PATHS = (
    "benchmarks/cognitive_eval/evaluate.py",
    "zoeos_integration/cognitive_transport.py",
    "zoeos_integration/cognitive_session.py",
    "zoeos_integration/chat_context.py",
    "zoeos_integration/attachment_context.py",
    "zoeos_integration/identity.py",
    "zoeos_integration/orchestrator.py",
    "zoeos_integration/skill_registry.py",
    "zoeos_integration/avatar_activity.py",
    "zoeos_integration/connectivity.py",
    "skills/evolution/service.py",
)
APPROVED_EXECUTION_SHA256 = {
    "benchmarks/cognitive_eval/evaluate.py": "473313d86c04c1c47d48082a2759f29af2aa5b57dd8b69fc6534a16954d8d2e1",
    "zoeos_integration/cognitive_transport.py": "061ef5ea2acb353bd7050e6d26ab91421b326ce92a8de5ece7183c14ba403416",
    "zoeos_integration/cognitive_session.py": "0ce8407f3aad4cc5a5c6d14624d5efef8fecfb337eb4e604054f18419ba3ed4c",
    "zoeos_integration/chat_context.py": "6fd681df69bc74f89ac1aecc99c81a2864bae4a27adc71b58cd69bd7f7732b8f",
    "zoeos_integration/attachment_context.py": "f86a131af545dd99af05e940ca825f5290f39e03d776ca3c1f88f6bc551219ea",
    "zoeos_integration/identity.py": "d6fc75b5aa630e0dd52adf812b188f3fa9ebd5a615621508cb9158bb825810dd",
    "zoeos_integration/orchestrator.py": "e5dd2f8a18563fcb55186f8ed4629a5cb7d957b353da0f0ac99e4a2685a0f839",
    "zoeos_integration/skill_registry.py": "6c105375958306b6fa34b0928e39222603399faa112598492bc29989fc87a2c1",
    "zoeos_integration/avatar_activity.py": "abff47acff47fe7c28e0cf831c4ec085d371092e589eed55a5d91e766f61e71f",
    "zoeos_integration/connectivity.py": "39af223a4fc7bed23af5aa1aca6264bdefc3dce2b3f5f839bde99e7143374afe",
    "skills/evolution/service.py": "3f4da9f4b1fa2f9ccfd1d97952f7db30795c1ff1f146ccd223855b935456add4"
}


class ApprovalError(ValueError):
    pass


def _commit_sha(value: Any) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-fA-F]{40}", value) is None:
        raise ApprovalError("approval_base_commit_full_sha_required")
    return value.lower()


def execution_fingerprints(root: Path, commit: str | None = None) -> dict[str, str | None]:
    """Hash reviewed execution files locally or read them from a pinned Git tree."""
    if commit is not None:
        commit = _commit_sha(commit)
        try:
            subprocess.run(["git", "cat-file", "-e", commit + "^{commit}"], cwd=root, check=True, capture_output=True)
        except subprocess.CalledProcessError as exc:
            raise ApprovalError("approval_execution_snapshot_unavailable") from exc
    result = {}
    for name in EXECUTION_PATHS:
        if commit is None:
            content = (root / name).read_bytes()
        else:
            try:
                content = subprocess.run(
                    ["git", "show", f"{commit}:{name}"], cwd=root,
                    check=True, capture_output=True,
                ).stdout
            except subprocess.CalledProcessError:
                result[name] = None
                continue
        result[name] = hashlib.sha256(content).hexdigest()
    return result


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
    if set(approved_execution_sha256) != set(EXECUTION_PATHS) or any(
        value is not None and (not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None)
        for value in approved_execution_sha256.values()
    ):
        raise ApprovalError("approval_pinned_execution_snapshot_invalid")
    if execution_sha256 != APPROVED_EXECUTION_SHA256:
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
        "execution_changes_from_pin": sorted(name for name in EXECUTION_PATHS if execution_sha256[name] != approved_execution_sha256[name]),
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
