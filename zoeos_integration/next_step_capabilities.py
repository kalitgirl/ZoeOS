from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any, Mapping
import hashlib
import json
import re

BACKLOG_SCHEMA = "zoeos.next-step-capability-backlog.v1"
BACKLOG_FILE = "NEXT_STEP_CAPABILITY_BACKLOG.json"
POLICY_FILE = "NEXT_STEP_POLICY.json"


def _canonical(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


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
            (completed if all((root / marker).exists() for marker in markers) else pending).append(candidate)
    except (TypeError, ValueError) as exc:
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
