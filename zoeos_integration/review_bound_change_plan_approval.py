from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json

from .bounded_change_plan import BoundedChangePlan

class ReviewBoundChangePlanApprovalError(ValueError):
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

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class ReviewBoundChangePlanApproval:
    """
    Bind one explicit human review decision to one exact v1.21 bounded
    change-plan fingerprint.

    Approval permits patch-draft preparation only. It freezes the reviewed
    file scope, required tests, and descriptive intents, while granting no
    authority to modify files, execute tests, stage, push, merge, release,
    or promote.
    """

    @staticmethod
    def _safe_rel(value):
        path = Path(str(value))
        if path.is_absolute() or ".." in path.parts:
            raise ReviewBoundChangePlanApprovalError(
                "reviewed_change_plan_path_escape"
            )
        rel = path.as_posix()
        if not rel or rel == ".":
            raise ReviewBoundChangePlanApprovalError(
                "reviewed_change_plan_path_invalid"
            )
        return rel

    def build(
        self,
        change_plan,
        *,
        reviewer_id,
        decision,
        review_note="",
        component_version,
    ):
        plan = dict(change_plan or {})
        verification = BoundedChangePlan.verify(plan)
        reasons = list(verification.reasons)

        reviewer = str(reviewer_id or "").strip()
        if not reviewer:
            reasons.append("reviewer_id_required")
        if decision not in {"approved", "rejected"}:
            reasons.append("decision_must_be_approved_or_rejected")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        files = tuple(
            self._safe_rel(x)
            for x in (plan.get("frozen_candidate_files") or [])
        )
        tests = tuple(
            str(x).strip()
            for x in (plan.get("required_test_ids") or [])
            if str(x).strip()
        )
        intents = tuple(
            {
                "path": self._safe_rel(dict(x).get("path")),
                "intent": str(dict(x).get("intent") or "").strip(),
            }
            for x in (plan.get("file_intents") or [])
        )

        if [x["path"] for x in intents] != list(files):
            reasons.append("reviewed_intents_must_match_frozen_scope")
        if not all(x["intent"] for x in intents):
            reasons.append("reviewed_intent_text_required")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise ReviewBoundChangePlanApprovalError("|".join(reasons))

        approved = decision == "approved"

        binding = {
            "schema_version": 1,
            "component_version": str(component_version),
            "source": "bounded_change_plan",
            "change_plan_fingerprint":
                plan["change_plan_fingerprint"],
            "scope_review_fingerprint":
                plan["scope_review_fingerprint"],
            "file_scope_proposal_fingerprint":
                plan["file_scope_proposal_fingerprint"],
            "detail_review_fingerprint":
                plan["detail_review_fingerprint"],
            "hypothesis_detail_fingerprint":
                plan["hypothesis_detail_fingerprint"],
            "review_binding_fingerprint":
                plan["review_binding_fingerprint"],
            "planner_fingerprint":
                plan["planner_fingerprint"],
            "summary_fingerprint":
                plan["summary_fingerprint"],
            "proposal_fingerprint":
                plan["proposal_fingerprint"],
            "trusted_scope_catalog_fingerprint":
                plan["trusted_scope_catalog_fingerprint"],
            "scope_id":
                plan["scope_id"],
            "approved_candidate_files":
                list(files),
            "approved_required_test_ids":
                list(tests),
            "approved_file_intents":
                list(intents),
            "reviewer_id":
                reviewer,
            "decision":
                decision,
            "review_note":
                str(review_note or ""),
            "approved_for_patch_draft_preparation":
                approved,
            "patch_draft_preparation_only":
                True,
            "scope_and_test_contract_frozen":
                True,
            "review_required_before_any_patch_is_accepted":
                True,
            "review_required_before_any_code_change":
                True,
            "advisory_only":
                True,
            "commands": [],
            "patches": [],
            "write_actions": [],
            "claims_files_modified": False,
            "claims_tests_executed": False,
            "execution_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        binding["change_plan_review_fingerprint"] = _sha256(
            _canonical(binding)
        )
        return binding

    @staticmethod
    def verify(binding):
        b = dict(binding or {})
        reasons = []

        fp = str(b.get("change_plan_review_fingerprint") or "")
        material = dict(b)
        material.pop("change_plan_review_fingerprint", None)

        if b.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("change_plan_review_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("change_plan_review_fingerprint_mismatch")

        for key in (
            "change_plan_fingerprint",
            "scope_review_fingerprint",
            "file_scope_proposal_fingerprint",
            "detail_review_fingerprint",
            "hypothesis_detail_fingerprint",
            "review_binding_fingerprint",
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
        if b.get("approved_for_patch_draft_preparation") is not approved:
            reasons.append("approval_state_mismatch")

        if b.get("patch_draft_preparation_only") is not True:
            reasons.append("patch_draft_preparation_only_required")
        if b.get("scope_and_test_contract_frozen") is not True:
            reasons.append("scope_and_test_contract_must_be_frozen")
        if b.get("review_required_before_any_patch_is_accepted") is not True:
            reasons.append("patch_acceptance_review_required")
        if b.get("review_required_before_any_code_change") is not True:
            reasons.append("code_change_review_required")
        if b.get("advisory_only") is not True:
            reasons.append("advisory_only_required")

        files = list(b.get("approved_candidate_files") or [])
        intents = list(b.get("approved_file_intents") or [])
        if [str(x.get("path") or "") for x in intents] != files:
            reasons.append("approved_intents_must_match_frozen_scope")
        if not tuple(b.get("approved_required_test_ids") or []):
            reasons.append("approved_required_test_ids_required")

        for key in ("commands", "patches", "write_actions"):
            if list(b.get(key) or []):
                reasons.append(key + "_must_be_empty")

        if b.get("claims_files_modified") is not False:
            reasons.append("claims_files_modified_must_be_false")
        if b.get("claims_tests_executed") is not False:
            reasons.append("claims_tests_executed_must_be_false")

        for key in (
            "execution_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if b.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
