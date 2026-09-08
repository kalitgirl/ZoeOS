from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Sequence
import ast
import hashlib
import json
import re

BACKLOG_SCHEMA = "zoeos.next-step-capability-backlog.v1"
BACKLOG_FILE = "NEXT_STEP_CAPABILITY_BACKLOG.json"
POLICY_FILE = "NEXT_STEP_POLICY.json"
COMPLETION_EVIDENCE_POLICY_FILE = "NEXT_STEP_COMPLETION_EVIDENCE_POLICY.json"
COMPLETION_EVIDENCE_POLICY_SCHEMA = "zoeos.next-step-completion-evidence-policy.v1"

_BUILTIN_CHECK_KINDS = {
    "nonempty",
    "json_field_equals",
    "json_version_at_least",
    "python_defines",
}
_AUTHORITY_FIELDS = (
    "may_execute_commands",
    "may_edit_files",
    "may_stage_or_push",
    "may_merge",
    "may_promote",
)
_AUTHORITY = {
    "mode": "advisory_inspection_only",
    **{field: False for field in _AUTHORITY_FIELDS},
}


def _canonical(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _safe_id(value: Any) -> str:
    text = re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")
    return text[:80] or "unknown"


def _safe_marker(value: Any) -> str:
    raw = str(value or "").replace("\\", "/").strip()
    if not raw:
        raise ValueError("empty_completion_marker")
    path = PurePosixPath(raw)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise ValueError("unsafe_completion_marker")
    return path.as_posix()


def _safe_completion_path(root: Path, marker: str) -> Path:
    root_resolved = root.resolve()
    path = root_resolved / marker
    resolved = path.resolve(strict=False)
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise ValueError(f"completion_marker_escapes_root:{marker}") from exc
    return resolved


def _parse_numeric_version(value: Any) -> tuple[int, int, int, int]:
    text = str(value or "").strip()
    if not re.fullmatch(r"\d+(?:\.\d+){0,3}", text):
        raise ValueError(f"invalid_numeric_version:{text}")
    parts = [int(part) for part in text.split(".")]
    return tuple((parts + [0, 0, 0, 0])[:4])


def _load_completion_evidence_policy(root: Path) -> dict[str, Any] | None:
    path = root / COMPLETION_EVIDENCE_POLICY_FILE
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("completion_evidence_policy_invalid") from exc
    if not isinstance(payload, Mapping):
        raise ValueError("completion_evidence_policy_invalid")
    if payload.get("schema") != COMPLETION_EVIDENCE_POLICY_SCHEMA:
        raise ValueError("completion_evidence_policy_schema_mismatch")
    version = str(payload.get("version") or "").strip()
    if not version:
        raise ValueError("completion_evidence_policy_version_missing")
    allowed_raw = payload.get("allowed_check_kinds")
    if not isinstance(allowed_raw, list) or not allowed_raw:
        raise ValueError("completion_evidence_policy_allowed_kinds_invalid")
    if not all(isinstance(item, str) and item in _BUILTIN_CHECK_KINDS for item in allowed_raw):
        raise ValueError("completion_evidence_policy_unknown_check_kind")
    if len(allowed_raw) != len(set(allowed_raw)):
        raise ValueError("completion_evidence_policy_duplicate_check_kind")
    try:
        max_checks = int(payload.get("max_checks_per_candidate"))
    except (TypeError, ValueError) as exc:
        raise ValueError("completion_evidence_policy_max_checks_invalid") from exc
    if not 1 <= max_checks <= 64:
        raise ValueError("completion_evidence_policy_max_checks_invalid")
    authority = payload.get("authority")
    if not isinstance(authority, Mapping):
        raise ValueError("completion_evidence_policy_authority_missing")
    if any(authority.get(field) is not False for field in _AUTHORITY_FIELDS):
        raise ValueError("completion_evidence_policy_authority_escalation")
    return {
        "version": version,
        "allowed_check_kinds": tuple(sorted(allowed_raw)),
        "max_checks_per_candidate": max_checks,
    }


def _normalise_completion_check(
    raw: Any,
    markers: Sequence[str],
    *,
    allowed_kinds: Sequence[str],
) -> dict[str, Any]:
    if not isinstance(raw, Mapping):
        raise ValueError("completion_check_must_be_object")
    kind = str(raw.get("kind") or "").strip()
    if kind not in allowed_kinds:
        raise ValueError(f"completion_check_kind_not_allowed:{kind}")
    path = _safe_marker(raw.get("path"))
    if path not in markers:
        raise ValueError(f"completion_check_path_not_declared_marker:{path}")

    if kind == "nonempty":
        return {"kind": kind, "path": path}

    if kind == "json_field_equals":
        field = str(raw.get("field") or "").strip()
        if not field or "." in field or "/" in field:
            raise ValueError("completion_check_json_field_invalid")
        value = raw.get("equals")
        if isinstance(value, (Mapping, list)) or value is None:
            raise ValueError("completion_check_json_equals_must_be_scalar")
        return {"kind": kind, "path": path, "field": field, "equals": value}

    if kind == "json_version_at_least":
        field = str(raw.get("field") or "version").strip()
        if not field or "." in field or "/" in field:
            raise ValueError("completion_check_json_field_invalid")
        minimum = str(raw.get("minimum") or "").strip()
        _parse_numeric_version(minimum)
        return {"kind": kind, "path": path, "field": field, "minimum": minimum}

    if kind == "python_defines":
        symbols = raw.get("symbols")
        if (
            not isinstance(symbols, list)
            or not symbols
            or not all(isinstance(item, str) and item.isidentifier() for item in symbols)
        ):
            raise ValueError("completion_check_python_symbols_invalid")
        if len(symbols) != len(set(symbols)):
            raise ValueError("completion_check_python_symbols_duplicate")
        return {"kind": kind, "path": path, "symbols": sorted(symbols)}

    raise ValueError(f"completion_check_kind_not_allowed:{kind}")


def _evaluate_one_check(path: Path, check: Mapping[str, Any]) -> dict[str, Any]:
    kind = str(check["kind"])
    if not path.exists() or not path.is_file():
        return {"ok": False, "reason": "marker_file_missing"}

    try:
        if kind == "nonempty":
            return {
                "ok": path.stat().st_size > 0,
                "reason": "ok" if path.stat().st_size > 0 else "marker_file_empty",
            }

        if kind in ("json_field_equals", "json_version_at_least"):
            payload = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(payload, Mapping):
                return {"ok": False, "reason": "json_marker_must_be_object"}
            field = str(check["field"])
            if field not in payload:
                return {"ok": False, "reason": f"json_field_missing:{field}"}
            if kind == "json_field_equals":
                ok = payload[field] == check["equals"]
                return {"ok": ok, "reason": "ok" if ok else f"json_field_mismatch:{field}"}
            current = _parse_numeric_version(payload[field])
            minimum = _parse_numeric_version(check["minimum"])
            ok = current >= minimum
            return {"ok": ok, "reason": "ok" if ok else f"json_version_too_old:{field}"}

        if kind == "python_defines":
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            defined = {
                node.name
                for node in tree.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            }
            missing = sorted(set(check["symbols"]) - defined)
            return {
                "ok": not missing,
                "reason": "ok" if not missing else "python_symbols_missing:" + ",".join(missing),
            }
    except (OSError, UnicodeError, json.JSONDecodeError, SyntaxError, ValueError) as exc:
        return {"ok": False, "reason": f"completion_check_unreadable:{type(exc).__name__}"}

    return {"ok": False, "reason": "completion_check_unhandled"}


def evaluate_completion_evidence(
    root: str | Path,
    *,
    proposal_id: str,
    completion_markers: Sequence[str],
    completion_checks: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Evaluate completion evidence without importing or executing project code."""
    root = Path(root)
    policy = _load_completion_evidence_policy(root)
    if policy is None:
        raise ValueError("completion_evidence_policy_required")
    markers = [_safe_marker(item) for item in completion_markers]
    if len(markers) != len(set(markers)):
        raise ValueError("duplicate_completion_marker")
    if len(completion_checks) > policy["max_checks_per_candidate"]:
        raise ValueError("too_many_completion_checks")

    checks = [
        _normalise_completion_check(
            item,
            markers,
            allowed_kinds=policy["allowed_check_kinds"],
        )
        for item in completion_checks
    ]
    check_results = []
    marker_presence = {}
    for marker in markers:
        path = _safe_completion_path(root, marker)
        marker_presence[marker] = bool(path.exists() and path.is_file())
    for check in checks:
        path = _safe_completion_path(root, check["path"])
        result = _evaluate_one_check(path, check)
        check_results.append({"check": check, **result})

    material = {
        "proposal_id": proposal_id,
        "policy_version": policy["version"],
        "completion_markers": sorted(markers),
        "completion_checks": sorted(
            checks,
            key=lambda item: (
                item["path"],
                item["kind"],
                json.dumps(item, sort_keys=True, separators=(",", ":")),
            ),
        ),
        "marker_presence": dict(sorted(marker_presence.items())),
        "check_results": sorted(
            check_results,
            key=lambda item: (
                item["check"]["path"],
                item["check"]["kind"],
                json.dumps(item["check"], sort_keys=True, separators=(",", ":")),
            ),
        ),
    }
    complete = all(marker_presence.values()) and all(item["ok"] for item in check_results)
    return {
        "status": "verified_complete" if complete else "incomplete",
        "complete": complete,
        "fingerprint_sha256": hashlib.sha256(_canonical(material)).hexdigest(),
        "material": material,
        "authority": dict(_AUTHORITY),
    }


def inspect_capability_backlog(root: str | Path) -> dict[str, Any]:
    """Validate and classify advisory next-step candidates without executing project code."""
    root = Path(root)
    policy_path = root / POLICY_FILE
    required = False
    if policy_path.exists():
        try:
            policy = json.loads(policy_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return _invalid("next_step_policy_invalid")
        if not isinstance(policy, Mapping):
            return _invalid("next_step_policy_invalid")
        required = bool(policy.get("capability_backlog_required"))

    path = root / BACKLOG_FILE
    if not path.exists():
        if required:
            return _invalid("required_capability_backlog_missing")
        return {
            "status": "absent",
            "fingerprint_sha256": None,
            "completed": [],
            "pending": [],
            "error": None,
        }

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return _invalid("capability_backlog_invalid_json")
    if not isinstance(payload, Mapping) or payload.get("schema") != BACKLOG_SCHEMA:
        return _invalid("capability_backlog_schema_mismatch")
    candidates = payload.get("candidates")
    if not isinstance(candidates, list):
        return _invalid("capability_backlog_candidates_must_be_list")

    seen: set[str] = set()
    completed: list[dict[str, Any]] = []
    pending: list[dict[str, Any]] = []
    try:
        for raw in candidates:
            if not isinstance(raw, Mapping):
                raise ValueError("candidate_must_be_object")
            proposal_id = str(raw.get("proposal_id") or "")
            if _safe_id(proposal_id) != proposal_id:
                raise ValueError(f"proposal_id_not_canonical:{proposal_id}")
            if proposal_id in seen:
                raise ValueError(f"duplicate_proposal_id:{proposal_id}")
            seen.add(proposal_id)

            title = str(raw.get("title") or "").strip()
            reason = str(raw.get("reason") or "").strip()
            risk = str(raw.get("risk") or "").strip()
            success = str(raw.get("success_condition") or "").strip()
            if not all((title, reason, risk, success)):
                raise ValueError(f"candidate_required_field_missing:{proposal_id}")
            if raw.get("executable") not in (None, False):
                raise ValueError(f"candidate_must_be_advisory:{proposal_id}")

            score = int(raw.get("score"))
            if not 0 <= score <= 100:
                raise ValueError(f"candidate_score_out_of_range:{proposal_id}")
            required_inputs = raw.get("required_inputs") or []
            if not isinstance(required_inputs, list) or not all(isinstance(item, str) for item in required_inputs):
                raise ValueError(f"candidate_required_inputs_invalid:{proposal_id}")
            marker_values = raw.get("completion_markers")
            if not isinstance(marker_values, list) or not marker_values:
                raise ValueError(f"candidate_completion_markers_required:{proposal_id}")
            markers = [_safe_marker(item) for item in marker_values]
            if len(markers) != len(set(markers)):
                raise ValueError(f"duplicate_completion_marker:{proposal_id}")
            for marker in markers:
                _safe_completion_path(root, marker)

            candidate = {
                "proposal_id": proposal_id,
                "title": title,
                "reason": reason,
                "risk": risk,
                "success_condition": success,
                "required_inputs": list(required_inputs),
                "completion_markers": markers,
                "score": score,
            }

            completion_checks = raw.get("completion_checks")
            if completion_checks is not None:
                if not isinstance(completion_checks, list) or not completion_checks:
                    raise ValueError(f"candidate_completion_checks_invalid:{proposal_id}")
                evidence = evaluate_completion_evidence(
                    root,
                    proposal_id=proposal_id,
                    completion_markers=markers,
                    completion_checks=completion_checks,
                )
                candidate["completion_evidence"] = evidence
                is_complete = evidence["complete"]
            else:
                is_complete = all(
                    _safe_completion_path(root, marker).exists()
                    and _safe_completion_path(root, marker).is_file()
                    for marker in markers
                )

            (completed if is_complete else pending).append(candidate)
    except (OSError, TypeError, ValueError) as exc:
        return _invalid(str(exc))

    completed.sort(key=lambda item: item["proposal_id"])
    pending.sort(key=lambda item: item["proposal_id"])
    material = {
        "schema": payload.get("schema"),
        "version": str(payload.get("version") or ""),
        "mode": str(payload.get("mode") or ""),
        "candidates": candidates,
    }
    return {
        "status": "verified",
        "fingerprint_sha256": hashlib.sha256(_canonical(material)).hexdigest(),
        "completed": completed,
        "pending": pending,
        "error": None,
    }


def _invalid(reason: str) -> dict[str, Any]:
    return {
        "status": "invalid",
        "fingerprint_sha256": None,
        "completed": [],
        "pending": [],
        "error": reason,
    }
