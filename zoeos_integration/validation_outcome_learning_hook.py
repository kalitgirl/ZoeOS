from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib
import json

from .context_bound_proposal_validation_gate import ContextBoundProposalValidationGate


class ValidationOutcomeLearningHookError(ValueError):
    pass


@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self):
        return asdict(self)


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sha256(value):
    return hashlib.sha256(value).hexdigest()


class ValidationOutcomeLearningHook:
    """Create a tamper-evident learning record from one verified validation decision and observed test outcome."""

    ALLOWED_OUTCOMES = {"success", "failure"}

    def record(self, validation_decision, outcome, *, component_version):
        decision = dict(validation_decision or {})
        observed = dict(outcome or {})
        reasons = []

        verification = ContextBoundProposalValidationGate.verify(decision)
        if not verification.ok:
            reasons.append("validation_decision_not_verified")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        status = str(observed.get("status") or "").strip().lower()
        if status not in self.ALLOWED_OUTCOMES:
            reasons.append("observed_status_invalid")

        executed_tests = [str(x).strip() for x in (observed.get("executed_tests") or []) if str(x).strip()]
        required_tests = [str(x).strip() for x in (decision.get("required_tests") or []) if str(x).strip()]
        if sorted(set(executed_tests)) != sorted(set(required_tests)):
            reasons.append("executed_tests_must_match_required_tests")

        evidence_fingerprint = str(observed.get("test_evidence_fingerprint") or "")
        if len(evidence_fingerprint) != 64:
            reasons.append("test_evidence_fingerprint_required")

        lessons = [str(x).strip() for x in (observed.get("reusable_lessons") or []) if str(x).strip()]
        if not lessons:
            reasons.append("reusable_lessons_required")

        failure_reasons = [str(x).strip() for x in (observed.get("failure_reasons") or []) if str(x).strip()]
        if status == "failure" and not failure_reasons:
            reasons.append("failure_reasons_required")
        if status == "success" and failure_reasons:
            reasons.append("failure_reasons_forbidden_on_success")

        if reasons:
            raise ValidationOutcomeLearningHookError("|".join(dict.fromkeys(reasons)))

        record = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "zoeos_validation_outcome_learning_record",
            "source_context_bound_validation_fingerprint": decision["context_bound_validation_fingerprint"],
            "candidate_id": decision["candidate_id"],
            "head_sha": decision["head_sha"],
            "current_branch": decision["current_branch"],
            "status": status,
            "executed_tests": executed_tests,
            "test_evidence_fingerprint": evidence_fingerprint,
            "reusable_lessons": lessons,
            "failure_reasons": failure_reasons,
            "success_count_delta": 1 if status == "success" else 0,
            "failure_count_delta": 1 if status == "failure" else 0,
            "learning_only": True,
            "execution_authorized": False,
            "code_modified": False,
            "repository_action_performed": False,
            "network_action_performed": False,
            "project_command_executed": False,
        }
        record["validation_outcome_learning_fingerprint"] = _sha256(_canonical(record))
        return record

    @staticmethod
    def verify(record):
        value = dict(record or {})
        reasons = []
        fp = str(value.get("validation_outcome_learning_fingerprint") or "")
        material = dict(value)
        material.pop("validation_outcome_learning_fingerprint", None)
        if value.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("validation_outcome_learning_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("validation_outcome_learning_fingerprint_mismatch")
        if value.get("status") not in ValidationOutcomeLearningHook.ALLOWED_OUTCOMES:
            reasons.append("status_invalid")
        if value.get("learning_only") is not True:
            reasons.append("learning_only_required")
        if value.get("execution_authorized") is not False:
            reasons.append("execution_authorized_must_be_false")
        for key in ("code_modified", "repository_action_performed", "network_action_performed", "project_command_executed"):
            if value.get(key) is not False:
                reasons.append(key + "_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
