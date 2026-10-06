"""Offline validation of the existing 28-request Cognitive evaluation approval."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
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


class ApprovalError(ValueError):
    pass


def validate_request_fields(request: Any) -> str:
    if not isinstance(request, dict):
        raise ApprovalError("approval_request_object_required")
    for field, expected in APPROVED_FIELDS.items():
        value = request.get(field)
        if type(value) is not type(expected) or value != expected:
            raise ApprovalError("approval_request_mismatch:" + field)
    base_commit = request.get("workflow_base_commit")
    if not isinstance(base_commit, str) or re.fullmatch(r"[0-9a-fA-F]{40}", base_commit) is None:
        raise ApprovalError("approval_base_commit_full_sha_required")
    return base_commit.lower()


def validate_request(
    request: Any,
    suite_content: bytes,
    profiles_content: bytes,
    approved_suite_content: bytes,
    approved_profiles_content: bytes,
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
    return {
        "ok": True,
        "suite_id": request["suite_id"],
        "profiles": request["profiles"],
        "requests_per_profile": len(tasks),
        "total_expected_requests": request["total_expected_requests"],
        "workflow_base_commit": base_commit,
        "network_used": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--base-only", action="store_true", help="print the validated base SHA for the Git ancestry check")
    parser.add_argument("--approved-suite", type=Path)
    parser.add_argument("--approved-profiles", type=Path)
    args = parser.parse_args(argv)
    directory = Path(__file__).resolve().parent
    try:
        request = json.loads(args.request.read_bytes())
        base_commit = validate_request_fields(request)
        if args.base_only:
            print(base_commit)
            return 0
        if args.approved_suite is None or args.approved_profiles is None:
            raise ApprovalError("approval_snapshots_required")
        result = validate_request(
            request,
            (directory / "tasks.json").read_bytes(),
            (directory / "profiles.json").read_bytes(),
            args.approved_suite.read_bytes(),
            args.approved_profiles.read_bytes(),
        )
    except ApprovalError as exc:
        result = {"ok": False, "error": str(exc)}
    except (OSError, ValueError, UnicodeError):
        result = {"ok": False, "error": "approval_input_unavailable_or_invalid_json"}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
