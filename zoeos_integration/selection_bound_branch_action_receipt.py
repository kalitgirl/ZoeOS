from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib
import json

class SelectionBoundBranchActionReceiptError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(v):
    return json.dumps(
        v,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class SelectionBoundBranchActionReceipt:
    """
    Seal evidence that a real branch creation matched an exact selection-bound
    next-step preparation.

    The observed branch name must match the prepared branch name, and both the
    observed base and initial head must equal the selected repository-verified
    parent. Skipped candidates can never become the observed base.

    Evidence-only: this component does not create branches or modify files.
    """

    @staticmethod
    def _verify_preparation(p):
        p = dict(p or {})
        reasons = []
        fp = str(p.get("selection_bound_next_step_fingerprint") or "")
        material = dict(p)
        material.pop("selection_bound_next_step_fingerprint", None)

        if p.get("schema_version") != 1:
            reasons.append("preparation_schema_version")
        if len(fp) != 64:
            reasons.append("selection_bound_next_step_fingerprint_missing")
        elif _sha(_canonical(material)) != fp:
            reasons.append("selection_bound_next_step_fingerprint_mismatch")

        parent = str(p.get("selected_parent_sha") or "")
        if len(parent) != 40:
            reasons.append("selected_parent_sha_required")
        if p.get("branch_base_sha") != parent:
            reasons.append("branch_base_must_equal_selected_parent")
        if parent in set(p.get("skipped_candidate_shas") or []):
            reasons.append("selected_parent_cannot_be_skipped_candidate")

        for key in (
            "branch_base_must_equal_selected_parent",
            "skipped_candidates_are_parent_ineligible",
            "selection_revalidation_required",
            "preparation_only",
        ):
            if p.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "branch_created",
            "files_modified",
            "repository_action_performed",
            "execution_authority",
            "branch_creation_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if p.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return tuple(dict.fromkeys(reasons))

    def build(self, preparation, observation, *, component_version):
        prep = dict(preparation or {})
        obs = dict(observation or {})
        reasons = list(self._verify_preparation(prep))

        branch = str(obs.get("branch_name") or "").strip()
        base_sha = str(obs.get("base_sha") or "").strip()
        initial_head_sha = str(obs.get("initial_head_sha") or "").strip()

        if not str(component_version or "").strip():
            reasons.append("component_version_required")
        if obs.get("action") != "create_branch":
            reasons.append("action_must_be_create_branch")
        if obs.get("success") is not True:
            reasons.append("success_required")

        if branch != str(prep.get("suggested_branch_name") or ""):
            reasons.append("observed_branch_name_mismatch")
        if base_sha != str(prep.get("selected_parent_sha") or ""):
            reasons.append("observed_base_sha_mismatch")
        if initial_head_sha != base_sha:
            reasons.append("initial_head_must_equal_base_sha")
        if base_sha in set(prep.get("skipped_candidate_shas") or []):
            reasons.append("skipped_candidate_cannot_be_observed_base")

        if obs.get("files_modified") is not False:
            reasons.append("branch_creation_observation_must_not_claim_file_modification")
        if obs.get("commits_created") is not False:
            reasons.append("branch_creation_observation_must_not_claim_commit_creation")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise SelectionBoundBranchActionReceiptError("|".join(reasons))

        identity = {
            "selection_bound_next_step_fingerprint":
                prep["selection_bound_next_step_fingerprint"],
            "branch_name": branch,
            "base_sha": base_sha,
            "initial_head_sha": initial_head_sha,
        }

        receipt = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "selection_bound_branch_action_receipt",
            "selection_bound_next_step_fingerprint":
                prep["selection_bound_next_step_fingerprint"],
            "stable_parent_selection_fingerprint":
                prep["stable_parent_selection_fingerprint"],
            "selected_parent_sha": prep["selected_parent_sha"],
            "skipped_candidate_shas":
                list(prep.get("skipped_candidate_shas") or []),
            "branch_name": branch,
            "base_sha": base_sha,
            "initial_head_sha": initial_head_sha,
            "action": "create_branch",
            "success": True,
            "branch_creation_observed": True,
            "branch_started_at_selected_verified_parent": True,
            "skipped_candidates_remained_parent_ineligible": True,
            "files_modified": False,
            "commits_created": False,
            "receipt_is_evidence_only": True,
            "dedupe_key": _sha(_canonical(identity)),
            "execution_authority": False,
            "file_modification_authority": False,
            "branch_creation_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        receipt["branch_action_receipt_fingerprint"] = _sha(
            _canonical(receipt)
        )
        return receipt

    @staticmethod
    def verify(receipt):
        r = dict(receipt or {})
        reasons = []

        fp = str(r.get("branch_action_receipt_fingerprint") or "")
        material = dict(r)
        material.pop("branch_action_receipt_fingerprint", None)

        if r.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("branch_action_receipt_fingerprint_missing")
        elif _sha(_canonical(material)) != fp:
            reasons.append("branch_action_receipt_fingerprint_mismatch")

        if r.get("base_sha") != r.get("selected_parent_sha"):
            reasons.append("base_must_equal_selected_parent")
        if r.get("initial_head_sha") != r.get("base_sha"):
            reasons.append("initial_head_must_equal_base")
        if r.get("base_sha") in set(r.get("skipped_candidate_shas") or []):
            reasons.append("skipped_candidate_cannot_be_base")

        for key in (
            "branch_creation_observed",
            "branch_started_at_selected_verified_parent",
            "skipped_candidates_remained_parent_ineligible",
            "receipt_is_evidence_only",
        ):
            if r.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "files_modified",
            "commits_created",
            "execution_authority",
            "file_modification_authority",
            "branch_creation_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
