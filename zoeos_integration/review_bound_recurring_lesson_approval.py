from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json

class ReviewBoundRecurringLessonApprovalError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")

def _sha(value):
    return hashlib.sha256(value).hexdigest()

class ReviewBoundRecurringLessonApproval:
    """
    Bind one explicit human review decision to exactly one v1.04 recurring-
    lesson proposal and the exact planner result that produced it.

    This is metadata only. It cannot execute, stage, push, merge, release,
    promote, or generate a regression recipe by itself.
    """

    @staticmethod
    def verify_planner_result(result):
        r = dict(result or {})
        reasons = []

        expected = str(r.get("planner_fingerprint") or "")
        material = dict(r)
        material.pop("planner_fingerprint", None)

        if r.get("schema_version") != 1:
            reasons.append("planner_schema_version")
        if len(expected) != 64:
            reasons.append("planner_fingerprint_missing")
        elif _sha(_canonical(material)) != expected:
            reasons.append("planner_fingerprint_mismatch")

        if r.get("required_review") is not True:
            reasons.append("planner_required_review_must_be_true")
        if r.get("advisory_only") is not True:
            reasons.append("planner_advisory_only_must_be_true")
        if r.get("ignored_success_lessons") is not True:
            reasons.append("success_lessons_must_be_ignored")
        if r.get("replay_recurrence_inherited_as_false") is not True:
            reasons.append("replay_recurrence_contract_required")

        for key in (
            "execution_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _proposal_fingerprint(proposal):
        return _sha(_canonical(dict(proposal or {})))

    def build(
        self,
        planner_result,
        *,
        proposal_id,
        reviewer_id,
        decision,
        review_note="",
        component_version,
    ):
        result = dict(planner_result or {})
        reasons = list(self.verify_planner_result(result))

        if decision not in {"approved", "rejected"}:
            reasons.append("decision_must_be_approved_or_rejected")

        reviewer = str(reviewer_id or "").strip()
        if not reviewer:
            reasons.append("reviewer_id_required")

        wanted = str(proposal_id or "").strip()
        if not wanted:
            reasons.append("proposal_id_required")

        matches = [
            dict(p)
            for p in (result.get("proposals") or [])
            if str(dict(p).get("proposal_id") or "") == wanted
        ]
        if len(matches) != 1:
            reasons.append("proposal_must_exist_exactly_once")

        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise ReviewBoundRecurringLessonApprovalError(
                "|".join(reasons)
            )

        proposal = matches[0]

        if proposal.get("required_review") is not True:
            raise ReviewBoundRecurringLessonApprovalError(
                "proposal_required_review_must_be_true"
            )
        if proposal.get("advisory_only") is not True:
            raise ReviewBoundRecurringLessonApprovalError(
                "proposal_advisory_only_must_be_true"
            )
        if proposal.get("executable") is not False:
            raise ReviewBoundRecurringLessonApprovalError(
                "proposal_executable_must_be_false"
            )

        proposal_fp = self._proposal_fingerprint(proposal)

        approval = {
            "schema_version": 1,
            "component_version": str(component_version),
            "planner_fingerprint": result["planner_fingerprint"],
            "summary_fingerprint": result["summary_fingerprint"],
            "proposal_id": wanted,
            "proposal_fingerprint": proposal_fp,
            "lesson_key": proposal["lesson_key"],
            "focus_test_ids": list(proposal["focus_test_ids"]),
            "distinct_event_count":
                int(proposal["distinct_event_count"]),
            "reviewer_id": reviewer,
            "decision": decision,
            "review_note": str(review_note or ""),
            "approved_for_regression_recipe_preparation":
                decision == "approved",
            "regression_recipe_preparation_only": True,
            "review_required_for_any_future_change": True,
            "execution_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
            "claims_executed": False,
            "claims_staged": False,
            "claims_pushed": False,
            "claims_merged": False,
            "claims_promoted": False,
        }
        approval["approval_fingerprint"] = _sha(
            _canonical(approval)
        )
        return approval

    @staticmethod
    def verify(approval):
        a = dict(approval or {})
        reasons = []

        expected = str(a.get("approval_fingerprint") or "")
        material = dict(a)
        material.pop("approval_fingerprint", None)

        if a.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(expected) != 64:
            reasons.append("approval_fingerprint_missing")
        elif _sha(_canonical(material)) != expected:
            reasons.append("approval_fingerprint_mismatch")

        for key in (
            "planner_fingerprint",
            "summary_fingerprint",
            "proposal_fingerprint",
        ):
            if len(str(a.get(key) or "")) != 64:
                reasons.append(key + "_required")

        if a.get("decision") not in {"approved", "rejected"}:
            reasons.append("invalid_decision")

        approved = a.get("decision") == "approved"
        if (
            a.get("approved_for_regression_recipe_preparation")
            is not approved
        ):
            reasons.append("approval_state_mismatch")

        if a.get("regression_recipe_preparation_only") is not True:
            reasons.append("recipe_preparation_only_required")
        if a.get("review_required_for_any_future_change") is not True:
            reasons.append("future_review_requirement_missing")

        for key in (
            "execution_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
            "claims_executed",
            "claims_staged",
            "claims_pushed",
            "claims_merged",
            "claims_promoted",
        ):
            if a.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(
            not reasons,
            tuple(dict.fromkeys(reasons)),
        )
