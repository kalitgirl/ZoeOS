from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json

from .approval_bound_regression_recipe_draft import (
    ApprovalBoundRegressionRecipeDraft,
)

class ReviewBoundRegressionDraftPreflightError(ValueError):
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

class ReviewBoundRegressionDraftPreflight:
    """
    Bind an explicit reviewer decision to one exact v1.06 draft recipe.

    An approved decision permits preflight preparation only. It does not
    modify project files, execute tests, stage changes, push, merge, release,
    or promote.
    """

    def build(
        self,
        draft_recipe,
        *,
        reviewer_id,
        decision,
        review_note="",
        component_version,
    ):
        draft = dict(draft_recipe or {})
        verification = ApprovalBoundRegressionRecipeDraft.verify(draft)
        reasons = list(verification.reasons)

        if decision not in {"approved", "rejected"}:
            reasons.append("decision_must_be_approved_or_rejected")

        reviewer = str(reviewer_id or "").strip()
        if not reviewer:
            reasons.append("reviewer_id_required")

        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        if draft.get("draft_only") is not True:
            reasons.append("draft_only_required")
        if draft.get("required_review") is not True:
            reasons.append("required_review_must_be_true")
        if draft.get("advisory_only") is not True:
            reasons.append("advisory_only_must_be_true")
        if draft.get("executable") is not False:
            reasons.append("draft_must_be_non_executable")
        if list(draft.get("commands") or []):
            reasons.append("draft_commands_must_be_empty")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise ReviewBoundRegressionDraftPreflightError(
                "|".join(reasons)
            )

        approved = decision == "approved"

        binding = {
            "schema_version": 1,
            "component_version": str(component_version),
            "source": "approval_bound_regression_recipe_draft",
            "draft_recipe_fingerprint":
                draft["draft_recipe_fingerprint"],
            "approval_fingerprint":
                draft["approval_fingerprint"],
            "planner_fingerprint":
                draft["planner_fingerprint"],
            "summary_fingerprint":
                draft["summary_fingerprint"],
            "proposal_id":
                draft["proposal_id"],
            "proposal_fingerprint":
                draft["proposal_fingerprint"],
            "trusted_scope_catalog_fingerprint":
                draft["trusted_scope_catalog_fingerprint"],
            "trusted_scope_ids":
                list(draft["trusted_scope_ids"]),
            "touched_files":
                list(draft["touched_files"]),
            "required_test_ids":
                list(draft["required_test_ids"]),
            "reviewer_id": reviewer,
            "decision": decision,
            "review_note": str(review_note or ""),
            "approved_for_preflight_preparation": approved,
            "preflight_preparation_only": True,
            "review_required_before_any_code_change": True,
            "execution_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
            "claims_modified_code": False,
            "claims_executed": False,
            "claims_staged": False,
            "claims_pushed": False,
            "claims_merged": False,
            "claims_promoted": False,
        }
        binding["preflight_review_fingerprint"] = _sha(
            _canonical(binding)
        )
        return binding

    @staticmethod
    def verify(binding):
        b = dict(binding or {})
        reasons = []

        expected = str(b.get("preflight_review_fingerprint") or "")
        material = dict(b)
        material.pop("preflight_review_fingerprint", None)

        if b.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(expected) != 64:
            reasons.append("preflight_review_fingerprint_missing")
        elif _sha(_canonical(material)) != expected:
            reasons.append("preflight_review_fingerprint_mismatch")

        for key in (
            "draft_recipe_fingerprint",
            "approval_fingerprint",
            "planner_fingerprint",
            "summary_fingerprint",
            "proposal_fingerprint",
            "trusted_scope_catalog_fingerprint",
        ):
            if len(str(b.get(key) or "")) != 64:
                reasons.append(key + "_required")

        if b.get("decision") not in {"approved", "rejected"}:
            reasons.append("invalid_decision")

        approved = b.get("decision") == "approved"
        if b.get("approved_for_preflight_preparation") is not approved:
            reasons.append("approval_state_mismatch")

        if b.get("preflight_preparation_only") is not True:
            reasons.append("preflight_preparation_only_required")
        if b.get("review_required_before_any_code_change") is not True:
            reasons.append("future_review_requirement_missing")

        if not tuple(b.get("touched_files") or []):
            reasons.append("touched_files_required")
        if not tuple(b.get("required_test_ids") or []):
            reasons.append("required_test_ids_required")

        for key in (
            "execution_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
            "claims_modified_code",
            "claims_executed",
            "claims_staged",
            "claims_pushed",
            "claims_merged",
            "claims_promoted",
        ):
            if b.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(
            not reasons,
            tuple(dict.fromkeys(reasons)),
        )
