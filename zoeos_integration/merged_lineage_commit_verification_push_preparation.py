from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class MergedLineageCommitVerificationPushPreparationError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class MergedLineageCommitVerificationPushPreparation:
    """
    Prepare a non-force push only when repository validation completed
    successfully on the exact local commit produced by the merged-lineage
    commit executor.

    Stable-parent source kind/rank are preserved in the push preparation so a
    verified merged lineage cannot silently downgrade after commit validation.

    Preparation-only: no push, merge, release, or promotion.
    """

    @staticmethod
    def _verify_commit_receipt(r):
        r=dict(r or {}); reasons=[]
        fp=str(r.get("commit_execution_fingerprint") or "")
        m=dict(r); m.pop("commit_execution_fingerprint",None)
        if r.get("schema_version")!=1:
            reasons.append("commit_receipt_schema_version")
        if len(fp)!=64:
            reasons.append("commit_execution_fingerprint_missing")
        elif _sha(_canonical(m))!=fp:
            reasons.append("commit_execution_fingerprint_mismatch")

        if len(str(r.get("parent_commit_sha") or ""))!=40:
            reasons.append("parent_commit_sha_required")
        if len(str(r.get("commit_sha") or ""))!=40:
            reasons.append("commit_sha_required")
        if r.get("parent_commit_sha")==r.get("commit_sha"):
            reasons.append("commit_must_advance_head")

        source=str(r.get("selected_source_kind") or "")
        rank=int(r.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1:
                reasons.append("verified_merge_source_rank_must_be_one")
            if r.get("merged_lineage_choice_preserved") is not True:
                reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0:
                reasons.append("verified_candidate_source_rank_must_be_zero")
            if r.get("merged_lineage_choice_preserved") is not False:
                reasons.append("candidate_choice_must_not_claim_merge_lineage")
        else:
            reasons.append("selected_source_kind_invalid")

        for key in (
            "selection_source_identity_preserved_through_commit",
            "exact_staged_set_reverified_before_commit",
            "exact_staged_hashes_reverified_before_commit",
            "exact_committed_path_set_verified",
            "index_clean_after_commit",
            "commit_created",
        ):
            if r.get(key) is not True:
                reasons.append(key+"_required")

        for key in (
            "push_performed","merge_performed",
            "promotion_performed","remote_mutation_performed",
        ):
            if r.get(key) is not False:
                reasons.append(key+"_must_be_false")

        return tuple(dict.fromkeys(reasons))

    def build(
        self,
        commit_receipt,
        validation_evidence,
        *,
        remote_name,
        target_branch,
        component_version,
    ):
        receipt=dict(commit_receipt or {})
        evidence=dict(validation_evidence or {})
        reasons=list(self._verify_commit_receipt(receipt))

        commit_sha=str(receipt.get("commit_sha") or "")
        candidate_sha=str(evidence.get("candidate_sha") or "")
        status=str(evidence.get("status") or "")
        conclusion=str(evidence.get("conclusion") or "")
        run=int(evidence.get("validation_run") or 0)
        number=int(evidence.get("validation_number") or 0)
        remote=str(remote_name or "").strip()
        branch=str(target_branch or "").strip()

        if candidate_sha!=commit_sha:
            reasons.append("validation_candidate_sha_mismatch")
        if status!="completed":
            reasons.append("validation_status_must_be_completed")
        if conclusion!="success":
            reasons.append("validation_conclusion_must_be_success")
        if run<=0:
            reasons.append("validation_run_required")
        if number<=0:
            reasons.append("validation_number_required")
        if remote!="origin":
            reasons.append("remote_name_must_be_origin")
        if branch!=str(receipt.get("branch_name") or ""):
            reasons.append("target_branch_must_match_commit_branch")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        reasons=tuple(dict.fromkeys(reasons))
        if reasons:
            raise MergedLineageCommitVerificationPushPreparationError("|".join(reasons))

        prep={
            "schema_version":1,
            "component_version":str(component_version),
            "record_kind":"merged_lineage_commit_verification_push_preparation",
            "commit_execution_fingerprint":receipt["commit_execution_fingerprint"],
            "commit_sha":commit_sha,
            "parent_commit_sha":receipt["parent_commit_sha"],
            "branch_name":receipt["branch_name"],
            "selected_parent_sha":receipt["selected_parent_sha"],
            "selected_source_kind":receipt["selected_source_kind"],
            "selected_source_rank":int(receipt["selected_source_rank"]),
            "merged_lineage_choice_preserved":receipt["merged_lineage_choice_preserved"],
            "selection_source_identity_preserved_through_push_preparation":True,
            "validation_candidate_sha":candidate_sha,
            "validation_status":status,
            "validation_conclusion":conclusion,
            "validation_run":run,
            "validation_number":number,
            "exact_commit_validation_verified":True,
            "remote_name":remote,
            "target_branch":branch,
            "push_permitted_next":True,
            "push_requires_exact_commit_sha":True,
            "push_requires_no_force":True,
            "preparation_only":True,
            "repository_action_performed":False,
            "push_performed":False,
            "merge_performed":False,
            "promotion_performed":False,
        }
        prep["push_preparation_fingerprint"]=_sha(_canonical(prep))
        return prep

    @staticmethod
    def verify(p):
        p=dict(p or {}); reasons=[]
        fp=str(p.get("push_preparation_fingerprint") or "")
        m=dict(p); m.pop("push_preparation_fingerprint",None)
        if p.get("schema_version")!=1:
            reasons.append("schema_version")
        if len(fp)!=64:
            reasons.append("push_preparation_fingerprint_missing")
        elif _sha(_canonical(m))!=fp:
            reasons.append("push_preparation_fingerprint_mismatch")

        if p.get("validation_candidate_sha")!=p.get("commit_sha"):
            reasons.append("validation_candidate_sha_mismatch")
        if p.get("validation_status")!="completed":
            reasons.append("validation_status_must_be_completed")
        if p.get("validation_conclusion")!="success":
            reasons.append("validation_conclusion_must_be_success")
        if p.get("remote_name")!="origin":
            reasons.append("remote_name_must_be_origin")
        if p.get("target_branch")!=p.get("branch_name"):
            reasons.append("target_branch_must_match_commit_branch")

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
            "selection_source_identity_preserved_through_push_preparation",
            "exact_commit_validation_verified",
            "push_permitted_next",
            "push_requires_exact_commit_sha",
            "push_requires_no_force",
            "preparation_only",
        ):
            if p.get(key) is not True:
                reasons.append(key+"_required")

        for key in (
            "repository_action_performed","push_performed",
            "merge_performed","promotion_performed",
        ):
            if p.get(key) is not False:
                reasons.append(key+"_must_be_false")

        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
