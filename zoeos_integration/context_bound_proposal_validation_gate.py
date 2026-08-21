from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib
import json


class ContextBoundProposalValidationGateError(ValueError):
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


class ContextBoundProposalValidationGate:
    """Validate a ranked candidate only against the exact verified proposal context that produced it."""

    PROTECTED_INVARIANTS = {
        "canonical_zoe_identity",
        "single_zoe_avatar",
        "owner_authorization_boundary",
        "stable_validation_gate",
        "no_destructive_unreviewed_changes",
    }

    @staticmethod
    def _verify_context(context):
        c = dict(context or {})
        reasons = []
        fp = str(c.get("proposal_context_fingerprint") or "")
        material = dict(c)
        material.pop("proposal_context_fingerprint", None)
        if c.get("schema_version") != 1:
            reasons.append("context_schema_version")
        if len(fp) != 64:
            reasons.append("proposal_context_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("proposal_context_fingerprint_mismatch")
        if c.get("new_proposal_permitted") is not True:
            reasons.append("proposal_context_not_permitted")
        if c.get("clean_repository") is not True:
            reasons.append("clean_repository_required")
        if c.get("protected_branch") is not False:
            reasons.append("protected_branch_forbidden")
        if c.get("read_only_context") is not True:
            reasons.append("read_only_context_required")
        if c.get("execution_authorized") is not False:
            reasons.append("context_execution_authorized_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _verify_ranking(ranking):
        r = dict(ranking or {})
        reasons = []
        fp = str(r.get("context_bound_ranking_fingerprint") or "")
        material = dict(r)
        material.pop("context_bound_ranking_fingerprint", None)
        if r.get("schema_version") != 1:
            reasons.append("ranking_schema_version")
        if len(fp) != 64:
            reasons.append("context_bound_ranking_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("context_bound_ranking_fingerprint_mismatch")
        if not dict(r.get("selected_candidate") or {}).get("candidate_id"):
            reasons.append("selected_candidate_required")
        if r.get("ranking_only") is not True:
            reasons.append("ranking_only_required")
        if r.get("execution_authorized") is not False:
            reasons.append("ranking_execution_authorized_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def validate(
        self,
        context,
        ranking,
        *,
        max_adaptive_risk=0.60,
        min_confidence=0.55,
        min_reversibility=0.70,
        min_testability=0.75,
        component_version,
    ):
        c = dict(context or {})
        r = dict(ranking or {})
        reasons = list(self._verify_context(c)) + list(self._verify_ranking(r))
        if not str(component_version or "").strip():
            reasons.append("component_version_required")
        if r.get("source_proposal_context_fingerprint") != c.get("proposal_context_fingerprint"):
            reasons.append("ranking_not_bound_to_context")

        candidate = dict(r.get("selected_candidate") or {})
        tests = [str(x).strip() for x in (candidate.get("required_tests") or []) if str(x).strip()]
        rollback = str(candidate.get("rollback_plan") or "").strip()
        if not tests:
            reasons.append("required_tests_missing")
        if not rollback:
            reasons.append("rollback_plan_missing")
        if set(candidate.get("touches_invariants") or []) & self.PROTECTED_INVARIANTS:
            reasons.append("protected_invariant_change_forbidden")

        risk = float(candidate.get("adaptive_risk", 1))
        confidence = float(candidate.get("confidence", 0))
        reversibility = float(candidate.get("reversibility", 0))
        testability = float(candidate.get("testability", 0))
        if risk > float(max_adaptive_risk):
            reasons.append("adaptive_risk_above_threshold")
        if confidence < float(min_confidence):
            reasons.append("confidence_below_threshold")
        if reversibility < float(min_reversibility):
            reasons.append("reversibility_below_threshold")
        if testability < float(min_testability):
            reasons.append("testability_below_threshold")
        if r.get("head_sha") != c.get("head_sha"):
            reasons.append("head_sha_context_drift")
        if r.get("current_branch") != c.get("current_branch"):
            reasons.append("branch_context_drift")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise ContextBoundProposalValidationGateError("|".join(reasons))

        decision = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "zoeos_context_bound_proposal_validation_decision",
            "source_proposal_context_fingerprint": c["proposal_context_fingerprint"],
            "source_context_bound_ranking_fingerprint": r["context_bound_ranking_fingerprint"],
            "candidate_id": candidate["candidate_id"],
            "head_sha": c["head_sha"],
            "current_branch": c["current_branch"],
            "adaptive_risk": round(risk, 6),
            "confidence": round(confidence, 6),
            "reversibility": round(reversibility, 6),
            "testability": round(testability, 6),
            "required_tests": tests,
            "rollback_plan": rollback,
            "context_binding_verified": True,
            "head_and_branch_freshness_verified": True,
            "protected_invariants_verified": True,
            "tests_verified_present": True,
            "rollback_verified_present": True,
            "execution_preparation_permitted_next": True,
            "validation_only": True,
            "execution_authorized": False,
            "code_modified": False,
            "repository_action_performed": False,
            "network_action_performed": False,
            "project_command_executed": False,
        }
        decision["context_bound_validation_fingerprint"] = _sha256(_canonical(decision))
        return decision

    @staticmethod
    def verify(decision):
        d = dict(decision or {})
        reasons = []
        fp = str(d.get("context_bound_validation_fingerprint") or "")
        material = dict(d)
        material.pop("context_bound_validation_fingerprint", None)
        if d.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("context_bound_validation_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("context_bound_validation_fingerprint_mismatch")
        for key in (
            "context_binding_verified",
            "head_and_branch_freshness_verified",
            "protected_invariants_verified",
            "tests_verified_present",
            "rollback_verified_present",
            "execution_preparation_permitted_next",
            "validation_only",
        ):
            if d.get(key) is not True:
                reasons.append(key + "_required")
        if d.get("execution_authorized") is not False:
            reasons.append("execution_authorized_must_be_false")
        for key in ("code_modified", "repository_action_performed", "network_action_performed", "project_command_executed"):
            if d.get(key) is not False:
                reasons.append(key + "_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
