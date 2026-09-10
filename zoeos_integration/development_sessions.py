"""Provenance-bound persistence for ZoeOS self-development sessions.

This module stores bounded, tamper-evident development state so a later process can
resume only when it is still operating on the same verified baseline. It does not
execute commands, edit project source, stage changes, push, merge, or promote builds.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from copy import deepcopy
from pathlib import Path
from typing import Any, Iterable, Mapping

SCHEMA = "zoeos.development-session.v1"
DEFAULT_STATE_PATH = Path(".zoeos_state/development_session.json")
PHASES = ("preflight", "implementation", "validation", "review", "promotion", "complete")
OUTCOMES = {"success", "failure"}
REVIEW_STATUSES = {"pending", "approved", "rejected"}
MAX_HISTORY = 64
REQUIRED_CHECKS = frozenset({
    "test_development_sessions",
    "test_development_session_provenance",
    "test_development_session_review_hold",
})
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")


class DevelopmentSessionError(ValueError):
    """Base exception for invalid or unsafe development-session operations."""


class DevelopmentSessionStale(DevelopmentSessionError):
    """Raised when saved state belongs to a different verified baseline."""


class DevelopmentSessionReviewHold(DevelopmentSessionError):
    """Raised when promotion is attempted without an explicit review approval."""


def _canonical_bytes(value: Mapping[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _digest_payload(state: Mapping[str, Any]) -> str:
    material = dict(state)
    material.pop("state_sha256", None)
    return hashlib.sha256(_canonical_bytes(material)).hexdigest()


def _require_text(name: str, value: Any, *, max_len: int = 256) -> str:
    if not isinstance(value, str) or not value or len(value) > max_len or "\x00" in value:
        raise DevelopmentSessionError(f"invalid_{name}")
    return value


def _require_sha256(name: str, value: Any) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise DevelopmentSessionError(f"invalid_{name}")
    return value


def _require_commit(value: Any) -> str:
    if not isinstance(value, str) or not _COMMIT_RE.fullmatch(value):
        raise DevelopmentSessionError("invalid_base_revision")
    return value


def _normalise_checks(checks: Iterable[str]) -> list[str]:
    if isinstance(checks, (str, bytes)):
        raise DevelopmentSessionError("checks_must_be_iterable_of_names")
    result: set[str] = set()
    for check in checks:
        result.add(_require_text("check_name", check, max_len=160))
    return sorted(result)


def _validate_state(state: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(state, Mapping):
        raise DevelopmentSessionError("state_not_object")
    data = deepcopy(dict(state))
    # Verify the exact parsed payload before defaults or normalization can
    # conceal changes to the persisted fields.
    expected_digest = data.get("state_sha256")
    _require_sha256("state_sha256", expected_digest)
    if _digest_payload(data) != expected_digest:
        raise DevelopmentSessionError("state_integrity_mismatch")
    if data.get("schema") != SCHEMA:
        raise DevelopmentSessionError("unsupported_schema")
    _require_text("session_id", data.get("session_id"), max_len=128)
    _require_text("base_version", data.get("base_version"), max_len=64)
    _require_commit(data.get("base_revision"))
    _require_sha256("baseline_fingerprint", data.get("baseline_fingerprint"))
    _require_text("candidate_id", data.get("candidate_id"), max_len=160)
    _require_sha256("package_fingerprint", data.get("package_fingerprint"))
    if data.get("phase") not in PHASES:
        raise DevelopmentSessionError("invalid_phase")
    if data.get("review_required") is not True:
        raise DevelopmentSessionError("invalid_review_required")
    if data.get("review_status") not in REVIEW_STATUSES:
        raise DevelopmentSessionError("invalid_review_status")
    completed_checks = data.get("completed_checks")
    if not isinstance(completed_checks, list) or completed_checks != _normalise_checks(completed_checks):
        raise DevelopmentSessionError("noncanonical_completed_checks")
    history = data.get("attempt_history")
    if not isinstance(history, list) or len(history) > MAX_HISTORY:
        raise DevelopmentSessionError("invalid_attempt_history")
    overflow = data.get("history_overflow")
    if overflow is not None:
        if (not isinstance(overflow, Mapping) or len(history) != MAX_HISTORY
                or data["phase"] == "complete" or overflow.get("phase") != data["phase"]
                or data["review_status"] == "approved" or data.get("approved_sequence") is not None
                or data.get("last_outcome") != overflow.get("outcome")
                or data.get("failure_reason") != (overflow.get("reason") if overflow.get("outcome") == "failure" else None)):
            raise DevelopmentSessionError("invalid_history_overflow")
    for index, item in enumerate(history + ([overflow] if overflow is not None else []), start=1):
        if not isinstance(item, Mapping) or item.get("sequence") != index:
            raise DevelopmentSessionError("invalid_attempt_sequence")
        if item.get("outcome") not in OUTCOMES:
            raise DevelopmentSessionError("invalid_attempt_outcome")
        _require_text("attempt_step", item.get("step"), max_len=160)
        if item.get("phase") not in PHASES[:-1]:
            raise DevelopmentSessionError("invalid_attempt_phase")
        if item["step"] == "validation" and item["phase"] != "validation":
            raise DevelopmentSessionError("validation_only_in_validation_phase")
        item_checks = _normalise_checks(item.get("checks", []))
        if item.get("checks") != item_checks:
            raise DevelopmentSessionError("noncanonical_attempt_checks")
        artifact_sha = item.get("artifact_sha256")
        if artifact_sha is not None:
            _require_sha256("artifact_sha256", artifact_sha)
        reason = item.get("reason")
        if item.get("outcome") == "failure" and not reason:
            raise DevelopmentSessionError("failure_reason_required")
        if reason is not None:
            _require_text("failure_reason", reason, max_len=1000)
    last_outcome = data.get("last_outcome")
    if last_outcome is not None and last_outcome not in OUTCOMES:
        raise DevelopmentSessionError("invalid_last_outcome")
    last_verified_step = data.get("last_verified_step")
    if last_verified_step is not None:
        _require_text("last_verified_step", last_verified_step, max_len=160)
    failure_reason = data.get("failure_reason")
    if failure_reason is not None:
        _require_text("failure_reason", failure_reason, max_len=1000)
    if data["review_status"] == "approved":
        if (data["phase"] not in {"review", "promotion", "complete"}
                or not history or data.get("approved_sequence") != len(history)
                or data["last_outcome"] != "success"):
            raise DevelopmentSessionError("approval_evidence_mismatch")
    elif data.get("approved_sequence") is not None:
        raise DevelopmentSessionError("approval_evidence_mismatch")
    if data["phase"] in {"review", "promotion", "complete"} and not _validation_succeeded(data):
        raise DevelopmentSessionError("successful_validation_evidence_required")
    if data["phase"] == "complete" and data["review_status"] != "approved":
        raise DevelopmentSessionReviewHold("review_approval_required")
    return data


def _validation_succeeded(state: Mapping[str, Any]) -> bool:
    # Only the latest evidence recorded during validation can open review.
    attempts = [item for item in state["attempt_history"] if item["phase"] == "validation"]
    if not attempts:
        return False
    latest = attempts[-1]
    return (latest["step"] == "validation" and latest["outcome"] == "success"
            and latest["artifact_sha256"] is not None
            and REQUIRED_CHECKS.issubset(latest["checks"]))


class DevelopmentSessionStore:
    """Atomic persistent store for one bounded self-development session."""

    def __init__(self, root: str | Path, state_path: str | Path = DEFAULT_STATE_PATH):
        self.root = Path(root).resolve()
        raw = Path(state_path)
        if not raw.parts or raw.is_absolute() or ".." in raw.parts:
            raise DevelopmentSessionError("unsafe_state_path")
        self.path = self.root.joinpath(raw)
        try:
            self.path.relative_to(self.root)
        except ValueError as exc:
            raise DevelopmentSessionError("unsafe_state_path") from exc

    def _assert_no_symlink_escape(self) -> None:
        current = self.root
        for part in self.path.relative_to(self.root).parts:
            current = current / part
            if current.is_symlink():
                raise DevelopmentSessionError("state_path_symlink_rejected")

    def exists(self) -> bool:
        return self.path.is_file()

    def create(
        self,
        *,
        session_id: str,
        base_version: str,
        base_revision: str,
        baseline_fingerprint: str,
        candidate_id: str,
        package_fingerprint: str,
        review_required: bool = True,
    ) -> dict[str, Any]:
        if review_required is not True:
            raise DevelopmentSessionReviewHold("review_is_mandatory")
        if self.path.exists():
            raise DevelopmentSessionError("session_already_exists")
        state: dict[str, Any] = {
            "schema": SCHEMA,
            "session_id": _require_text("session_id", session_id, max_len=128),
            "base_version": _require_text("base_version", base_version, max_len=64),
            "base_revision": _require_commit(base_revision),
            "baseline_fingerprint": _require_sha256("baseline_fingerprint", baseline_fingerprint),
            "candidate_id": _require_text("candidate_id", candidate_id, max_len=160),
            "package_fingerprint": _require_sha256("package_fingerprint", package_fingerprint),
            "phase": "preflight",
            "completed_checks": [],
            "review_required": True,
            "review_status": "pending",
            "approved_sequence": None,
            "last_verified_step": None,
            "last_outcome": None,
            "failure_reason": None,
            "attempt_history": [],
            "history_overflow": None,
        }
        return self._save(state)

    def load(self) -> dict[str, Any]:
        self._assert_no_symlink_escape()
        if not self.path.is_file():
            raise DevelopmentSessionError("session_not_found")
        try:
            raw = self.path.read_text(encoding="utf-8")
            state = json.loads(raw)
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise DevelopmentSessionError("session_unreadable") from exc
        return _validate_state(state)

    def _save(self, state: Mapping[str, Any]) -> dict[str, Any]:
        """Internal persistence; callers must use the checked transition methods."""
        self._assert_no_symlink_escape()
        material = deepcopy(dict(state))
        material["state_sha256"] = _digest_payload(material)
        material = _validate_state(material)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._assert_no_symlink_escape()
        tmp = self.path.with_name(f".{self.path.name}.{os.getpid()}.tmp")
        data = json.dumps(material, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        try:
            with tmp.open("x", encoding="utf-8") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.path)
        finally:
            if tmp.exists():
                tmp.unlink()
        return deepcopy(material)

    def _save_outcome(self, state: Mapping[str, Any]) -> dict[str, Any]:
        saved = self._save(state)
        if saved.get("history_overflow") is not None:
            # Approval and the first overflow event are durably held before
            # reporting the capacity error. The original history stays intact.
            raise DevelopmentSessionError("attempt_history_limit_reached:session_held")
        return saved

    @staticmethod
    def _require_active(state: Mapping[str, Any]) -> None:
        if state.get("history_overflow") is not None:
            raise DevelopmentSessionError("session_history_exhausted")

    def resume(self, *, expected_base_revision: str, expected_baseline_fingerprint: str,
               expected_package_fingerprint: str) -> dict[str, Any]:
        expected_package = _require_sha256("package_fingerprint", expected_package_fingerprint)
        expected_revision = _require_commit(expected_base_revision)
        expected_fingerprint = _require_sha256("baseline_fingerprint", expected_baseline_fingerprint)
        state = self.load()
        drift: list[str] = []
        if state["base_revision"] != expected_revision:
            drift.append("base_revision")
        if state["baseline_fingerprint"] != expected_fingerprint:
            drift.append("baseline_fingerprint")
        if state["package_fingerprint"] != expected_package:
            drift.append("package_fingerprint")
        if drift:
            raise DevelopmentSessionStale("stale_session:" + ",".join(drift))
        return state

    def advance_phase(self, target_phase: str) -> dict[str, Any]:
        if target_phase not in PHASES:
            raise DevelopmentSessionError("invalid_phase")
        state = self.load()
        self._require_active(state)
        current_index = PHASES.index(state["phase"])
        target_index = PHASES.index(target_phase)
        if target_index != current_index + 1:
            raise DevelopmentSessionError("phase_must_advance_one_step")
        validation_succeeded = _validation_succeeded(state)
        if target_phase == "review" and not validation_succeeded:
            raise DevelopmentSessionError("successful_validation_evidence_required")
        if target_phase in {"promotion", "complete"} and state["review_status"] != "approved":
            raise DevelopmentSessionReviewHold("review_approval_required")
        if target_phase in {"promotion", "complete"} and not validation_succeeded:
            raise DevelopmentSessionError("successful_validation_evidence_required")
        if target_phase == "complete" and state["last_outcome"] != "success":
            raise DevelopmentSessionError("latest_outcome_must_be_success")
        state["phase"] = target_phase
        return self._save(state)

    def approve_review(self) -> dict[str, Any]:
        state = self.load()
        self._require_active(state)
        if state["phase"] != "review":
            raise DevelopmentSessionError("review_approval_only_in_review_phase")
        if state["last_outcome"] != "success":
            raise DevelopmentSessionError("latest_outcome_must_be_success")
        state["review_status"] = "approved"
        state["approved_sequence"] = len(state["attempt_history"])
        return self._save(state)

    def reject_review(self, reason: str) -> dict[str, Any]:
        state = self.load()
        if state["phase"] != "review":
            raise DevelopmentSessionError("review_rejection_only_in_review_phase")
        self._append_outcome(state, outcome="failure", step="review", reason=reason)
        state["review_status"] = "rejected"
        return self._save_outcome(state)

    def record_outcome(
        self,
        *,
        outcome: str,
        step: str,
        checks: Iterable[str] = (),
        artifact_sha256: str | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        if outcome not in OUTCOMES:
            raise DevelopmentSessionError("invalid_outcome")
        state = self.load()
        if state["phase"] == "complete":
            raise DevelopmentSessionError("session_terminal")
        self._append_outcome(state, outcome=outcome, step=step, checks=checks,
                             artifact_sha256=artifact_sha256, reason=reason)
        return self._save_outcome(state)

    @staticmethod
    def _append_outcome(state: dict[str, Any], *, outcome: str, step: str,
                        checks: Iterable[str] = (), artifact_sha256: str | None = None,
                        reason: str | None = None) -> None:
        DevelopmentSessionStore._require_active(state)
        step = _require_text("attempt_step", step, max_len=160)
        if step == "validation" and state["phase"] != "validation":
            raise DevelopmentSessionError("validation_only_in_validation_phase")
        checks_list = _normalise_checks(checks)
        if outcome == "success" and not checks_list:
            raise DevelopmentSessionError("success_requires_checks")
        if outcome == "success" and step == "validation" and artifact_sha256 is None:
            raise DevelopmentSessionError("validation_success_requires_artifact_sha256")
        if outcome == "success" and step == "validation" and not REQUIRED_CHECKS.issubset(checks_list):
            raise DevelopmentSessionError("required_validation_checks_missing")
        if outcome == "failure" and not reason:
            raise DevelopmentSessionError("failure_reason_required")
        if artifact_sha256 is not None:
            artifact_sha256 = _require_sha256("artifact_sha256", artifact_sha256)
            if state["phase"] in {"review", "promotion"}:
                validated = [item for item in state["attempt_history"]
                             if item["phase"] == "validation"][-1]
                if artifact_sha256 != validated["artifact_sha256"]:
                    raise DevelopmentSessionError("validated_artifact_mismatch")
        if reason is not None:
            reason = _require_text("failure_reason", reason, max_len=1000)
        attempt = {
            "sequence": len(state["attempt_history"]) + 1,
            "phase": state["phase"],
            "outcome": outcome,
            "step": step,
            "checks": checks_list,
            "artifact_sha256": artifact_sha256,
            "reason": reason,
        }
        identity = {key: value for key, value in attempt.items() if key != "sequence"}
        replay_history = state["attempt_history"]
        if outcome == "failure":
            # A failure recurring after successful evidence is a new safety
            # event, including after reapproval. Only failures since the most
            # recent success can be replays of the current failed state.
            for index in range(len(replay_history) - 1, -1, -1):
                if replay_history[index]["outcome"] == "success":
                    replay_history = replay_history[index + 1:]
                    break
        if any({key: value for key, value in prior.items() if key != "sequence"} == identity
               for prior in replay_history):
            raise DevelopmentSessionError("duplicate_outcome")
        # Any new evidence invalidates approval of the previous snapshot.
        state["review_status"] = "pending"
        state["approved_sequence"] = None
        if len(state["attempt_history"]) == MAX_HISTORY:
            # One bounded terminal slot preserves the first refused event.
            # Further operations cannot overwrite it or revive the session.
            state["history_overflow"] = attempt
        else:
            state["attempt_history"].append(attempt)
        state["last_outcome"] = outcome
        state["last_verified_step"] = step if outcome == "success" else state.get("last_verified_step")
        state["failure_reason"] = reason if outcome == "failure" else None
        if outcome == "success":
            state["completed_checks"] = sorted(set(state["completed_checks"]) | set(checks_list))

    def learning_summary(self) -> dict[str, Any]:
        state = self.load()
        overflow = state.get("history_overflow")
        attempts = state["attempt_history"] + ([overflow] if overflow is not None else [])
        successes = sum(item["outcome"] == "success" for item in attempts)
        failures = len(attempts) - successes
        if overflow is not None:
            next_safe_action = "start_new_session"
        elif state["review_required"] and state["phase"] == "review" and state["review_status"] != "approved":
            next_safe_action = "hold_for_review"
        elif state["last_outcome"] == "failure":
            next_safe_action = "repair_failed_step"
        elif state["phase"] == "complete":
            next_safe_action = "prepare_next_candidate"
        else:
            next_safe_action = "continue_current_session"
        return {
            "session_id": state["session_id"],
            "candidate_id": state["candidate_id"],
            "phase": state["phase"],
            "successful_attempts": successes,
            "failed_attempts": failures,
            "completed_checks": list(state["completed_checks"]),
            "last_verified_step": state["last_verified_step"],
            "failure_reason": state["failure_reason"],
            "history_exhausted": overflow is not None,
            "next_safe_action": next_safe_action,
        }
