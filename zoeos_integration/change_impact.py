from __future__ import annotations

import fnmatch
import hashlib
import json
from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Sequence

POLICY_SCHEMA = "zoeos.change-impact-policy.v1"
EVIDENCE_SCHEMA = "zoeos.change-impact-evidence.v1"
_AUTHORITY_FIELDS = (
    "may_execute_commands",
    "may_edit_files",
    "may_stage_or_push",
    "may_merge",
    "may_promote",
)


class ChangeImpactError(ValueError):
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


def _normalise_relative(value: str, *, allow_glob: bool = False) -> str:
    raw = str(value or "").strip().replace("\\", "/")
    if not raw:
        raise ChangeImpactError("empty_path")
    if any(ord(char) < 32 for char in raw):
        raise ChangeImpactError("control_character_in_path")
    path = PurePosixPath(raw)
    if path.is_absolute():
        raise ChangeImpactError("absolute_path")
    if any(part in ("", ".", "..") for part in path.parts):
        raise ChangeImpactError("path_traversal")
    normalised = path.as_posix()
    if not allow_glob and any(char in normalised for char in "*?[]"):
        raise ChangeImpactError("glob_not_allowed")
    return normalised


def _normalise_test_path(value: str) -> str:
    path = _normalise_relative(value)
    if not path.startswith("tests/") or not path.endswith(".py"):
        raise ChangeImpactError("required_test_must_be_python_under_tests")
    return path


def _normalise_rule(raw: Mapping[str, Any]) -> dict[str, Any]:
    rule_id = str(raw.get("rule_id", "")).strip()
    if not rule_id:
        raise ChangeImpactError("missing_rule_id")
    globs = raw.get("path_globs")
    required_tests = raw.get("required_tests")
    if not isinstance(globs, list) or not globs:
        raise ChangeImpactError(f"missing_path_globs:{rule_id}")
    if not isinstance(required_tests, list) or not required_tests:
        raise ChangeImpactError(f"missing_required_tests:{rule_id}")
    return {
        "rule_id": rule_id,
        "path_globs": sorted({_normalise_relative(item, allow_glob=True) for item in globs}),
        "required_tests": sorted({_normalise_test_path(item) for item in required_tests}),
    }


def validate_change_impact_policy(policy: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(policy, Mapping):
        raise ChangeImpactError("policy_must_be_object")
    if policy.get("schema") != POLICY_SCHEMA:
        raise ChangeImpactError("policy_schema_mismatch")
    version = str(policy.get("version", "")).strip()
    if not version:
        raise ChangeImpactError("missing_policy_version")

    raw_rules = policy.get("rules")
    if not isinstance(raw_rules, list) or not raw_rules:
        raise ChangeImpactError("policy_rules_missing")
    rules = [_normalise_rule(item) for item in raw_rules if isinstance(item, Mapping)]
    if len(rules) != len(raw_rules):
        raise ChangeImpactError("policy_rule_must_be_object")
    rule_ids = [item["rule_id"] for item in rules]
    if len(rule_ids) != len(set(rule_ids)):
        raise ChangeImpactError("duplicate_rule_id")

    raw_coverage_globs = policy.get("coverage_required_globs", [])
    if not isinstance(raw_coverage_globs, list):
        raise ChangeImpactError("coverage_required_globs_must_be_list")
    coverage_globs = sorted(
        {_normalise_relative(item, allow_glob=True) for item in raw_coverage_globs}
    )

    authority = policy.get("authority")
    if not isinstance(authority, Mapping):
        raise ChangeImpactError("authority_missing")
    if any(authority.get(field) is not False for field in _AUTHORITY_FIELDS):
        raise ChangeImpactError("authority_escalation")

    return {
        "schema": POLICY_SCHEMA,
        "version": version,
        "mode": "advisory_validation_only",
        "coverage_required_globs": coverage_globs,
        "rules": sorted(rules, key=lambda item: item["rule_id"]),
        "authority": {
            "mode": "advisory_validation_only",
            **{field: False for field in _AUTHORITY_FIELDS},
        },
    }


def load_change_impact_policy(path: str | Path) -> dict[str, Any]:
    policy_path = Path(path)
    try:
        payload = json.loads(policy_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ChangeImpactError(f"policy_unreadable:{type(exc).__name__}") from exc
    return validate_change_impact_policy(payload)


def evaluate_change_impact(
    policy: Mapping[str, Any],
    touched_files: Sequence[str],
    declared_tests: Sequence[str],
) -> dict[str, Any]:
    validated = validate_change_impact_policy(policy)
    files = sorted({_normalise_relative(item) for item in touched_files})
    tests = sorted({_normalise_test_path(item) for item in declared_tests})

    matched_rules: list[dict[str, Any]] = []
    required_tests: set[str] = set()
    matched_by_file: dict[str, list[str]] = {path: [] for path in files}

    for rule in validated["rules"]:
        matching_files = sorted(
            path
            for path in files
            if any(fnmatch.fnmatchcase(path, pattern) for pattern in rule["path_globs"])
        )
        if not matching_files:
            continue
        matched_rules.append(
            {
                "rule_id": rule["rule_id"],
                "matching_files": matching_files,
                "required_tests": list(rule["required_tests"]),
            }
        )
        required_tests.update(rule["required_tests"])
        for path in matching_files:
            matched_by_file[path].append(rule["rule_id"])

    coverage_required_files = sorted(
        path
        for path in files
        if any(fnmatch.fnmatchcase(path, pattern) for pattern in validated["coverage_required_globs"])
    )
    uncovered_files = sorted(
        path for path in coverage_required_files if not matched_by_file[path]
    )
    required = sorted(required_tests)
    missing = sorted(set(required) - set(tests))

    result: dict[str, Any] = {
        "schema": EVIDENCE_SCHEMA,
        "policy_version": validated["version"],
        "touched_files": files,
        "declared_tests": tests,
        "matched_rules": sorted(matched_rules, key=lambda item: item["rule_id"]),
        "required_tests": required,
        "missing_required_tests": missing,
        "uncovered_files": uncovered_files,
        "valid": not missing and not uncovered_files,
        "authority": {
            "mode": "advisory_validation_only",
            **{field: False for field in _AUTHORITY_FIELDS},
        },
    }
    result["fingerprint_sha256"] = _fingerprint(result)
    return result
