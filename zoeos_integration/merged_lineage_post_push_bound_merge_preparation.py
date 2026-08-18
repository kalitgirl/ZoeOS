from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class MergedLineagePostPushBoundMergePreparationError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class MergedLineagePostPushBoundMergePreparation:
    """
    Prepare a merge only when a fresh PR snapshot still exactly matches a
    merged-lineage-aware post-push verification decision.

    The selected stable-parent source kind/rank are copied into the merge
    preparation and fingerprinted so lineage identity cannot silently downgrade
    at the PR merge boundary.

    Preparation-only. No merge, push, release, branch deletion, or promotion.
    """

    @staticmethod
    def _verify_post_push(decision):
        d=dict(decision or {}); reasons=[]
        fp=str(d.get("post_push_verification_fingerprint") or "")
        m=dict(d); m.pop("post_push_verification_fingerprint",None)
        if d.get("schema_version")!=1:
            reasons.append("post_push_schema_version")
        if len(fp)!=64:
            reasons.append("post_push_verification_fingerprint_missing")
        elif _sha(_canonical(m))!=fp:
            reasons.append("post_push_verification_fingerprint_mismatch")

        if d.get("observed_remote_sha")!=d.get("pushed_commit_sha"):
            reasons.append("remote_sha_must_equal_pushed_commit")
        if d.get("validation_candidate_sha")!=d.get("pushed_commit_sha"):
            reasons.append("validation_sha_must_equal_pushed_commit")
        if d.get("validation_status")!="completed":
            reasons.append("validation_status_must_be_completed")
        if d.get("validation_conclusion")!="success":
            reasons.append("validation_conclusion_must_be_success")

        source=str(d.get("selected_source_kind") or "")
        rank=int(d.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1:
                reasons.append("verified_merge_source_rank_must_be_one")
            if d.get("merged_lineage_choice_preserved") is not True:
                reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0:
                reasons.append("verified_candidate_source_rank_must_be_zero")
            if d.get("merged_lineage_choice_preserved") is not False:
                reasons.append("candidate_choice_must_not_claim_merge_lineage")
        else:
            reasons.append("selected_source_kind_invalid")

        for key in (
            "selection_source_identity_preserved_through_post_push_verification",
            "remote_still_matches_pushed_sha",
            "repository_validation_matches_pushed_sha",
            "repository_validation_completed_success",
            "merge_preparation_permitted_next",
            "decision_advisory_only",
        ):
            if d.get(key) is not True:
                reasons.append(key+"_required")

        if d.get("stable_promotion_permitted_next") is not False:
            reasons.append("stable_promotion_must_remain_blocked")

        for key in ("merge_performed","promotion_performed","release_performed","push_performed"):
            if d.get(key) is not False:
                reasons.append(key+"_must_be_false")

        return tuple(dict.fromkeys(reasons))

    def build(
        self,
        post_push_decision,
        pull_request,
        *,
        intended_base_branch,
        intended_base_sha,
        component_version,
    ):
        decision=dict(post_push_decision or {})
        pr=dict(pull_request or {})
        reasons=list(self._verify_post_push(decision))

        pushed_sha=str(decision.get("pushed_commit_sha") or "")
        pushed_branch=str(decision.get("target_branch") or "")
        base_branch=str(intended_base_branch or "").strip()
        base_sha=str(intended_base_sha or "").strip()

        if not str(component_version or "").strip():
            reasons.append("component_version_required")
        if not base_branch:
            reasons.append("intended_base_branch_required")
        if len(base_sha)!=40:
            reasons.append("intended_base_sha_required")

        if int(pr.get("number") or 0)<=0:
            reasons.append("pull_request_number_required")
        if pr.get("state")!="open":
            reasons.append("pull_request_must_be_open")
        if pr.get("merged") is not False:
            reasons.append("pull_request_must_be_unmerged")
        if pr.get("draft") is not True:
            reasons.append("pull_request_must_remain_draft")
        if pr.get("mergeable") is not True:
            reasons.append("pull_request_must_be_mergeable")

        if str(pr.get("head_sha") or "")!=pushed_sha:
            reasons.append("pull_request_head_sha_mismatch")
        if str(pr.get("head") or "")!=pushed_branch:
            reasons.append("pull_request_head_branch_mismatch")
        if str(pr.get("base") or "")!=base_branch:
            reasons.append("pull_request_base_branch_mismatch")
        if str(pr.get("base_sha") or "")!=base_sha:
            reasons.append("pull_request_base_sha_mismatch")

        reasons=tuple(dict.fromkeys(reasons))
        if reasons:
            raise MergedLineagePostPushBoundMergePreparationError("|".join(reasons))

        prep={
            "schema_version":1,
            "component_version":str(component_version),
            "record_kind":"merged_lineage_post_push_bound_merge_preparation",
            "post_push_verification_fingerprint":decision["post_push_verification_fingerprint"],
            "pull_request_number":int(pr["number"]),
            "pull_request_url":str(pr.get("url") or ""),
            "head_branch":pushed_branch,
            "head_sha":pushed_sha,
            "base_branch":base_branch,
            "base_sha":base_sha,
            "selected_parent_sha":decision["selected_parent_sha"],
            "selected_source_kind":decision["selected_source_kind"],
            "selected_source_rank":int(decision["selected_source_rank"]),
            "merged_lineage_choice_preserved":decision["merged_lineage_choice_preserved"],
            "selection_source_identity_preserved_through_merge_preparation":True,
            "validation_run":int(decision.get("validation_run") or 0),
            "validation_number":int(decision.get("validation_number") or 0),
            "exact_validated_head_verified":True,
            "exact_verified_base_verified":True,
            "pull_request_open_unmerged_mergeable":True,
            "pull_request_remains_draft":True,
            "merge_permitted_next":True,
            "merge_requires_expected_head_sha":True,
            "stable_promotion_permitted_next":False,
            "preparation_only":True,
            "merge_performed":False,
            "promotion_performed":False,
            "release_performed":False,
            "push_performed":False,
            "branch_deleted":False,
        }
        prep["merge_preparation_fingerprint"]=_sha(_canonical(prep))
        return prep

    @staticmethod
    def verify(p):
        p=dict(p or {}); reasons=[]
        fp=str(p.get("merge_preparation_fingerprint") or "")
        m=dict(p); m.pop("merge_preparation_fingerprint",None)
        if p.get("schema_version")!=1:
            reasons.append("schema_version")
        if len(fp)!=64:
            reasons.append("merge_preparation_fingerprint_missing")
        elif _sha(_canonical(m))!=fp:
            reasons.append("merge_preparation_fingerprint_mismatch")

        source=str(p.get("selected_source_kind") or "")
        rank=int(p.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1:
                reasons.append("verified_merge_source_rank_must_be_one")
            if p.get("merged_lineage_choice_preserved") is not True:
                reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0:
                reasons.append("verified_candidate_source_rank_must_be_zero")
        else:
            reasons.append("selected_source_kind_invalid")

        for key in (
            "selection_source_identity_preserved_through_merge_preparation",
            "exact_validated_head_verified",
            "exact_verified_base_verified",
            "pull_request_open_unmerged_mergeable",
            "pull_request_remains_draft",
            "merge_permitted_next",
            "merge_requires_expected_head_sha",
            "preparation_only",
        ):
            if p.get(key) is not True:
                reasons.append(key+"_required")

        if p.get("stable_promotion_permitted_next") is not False:
            reasons.append("stable_promotion_must_remain_blocked")

        for key in ("merge_performed","promotion_performed","release_performed","push_performed","branch_deleted"):
            if p.get(key) is not False:
                reasons.append(key+"_must_be_false")

        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
