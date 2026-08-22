from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json

class MergedLineagePostPushVerificationGateError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
def _h(v): return hashlib.sha256(v).hexdigest()

class MergedLineagePostPushVerificationGate:
    @staticmethod
    def _verify_push_receipt(r):
        r=dict(r or {}); reasons=[]
        fp=str(r.get("push_execution_fingerprint") or "")
        m=dict(r); m.pop("push_execution_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("push_receipt_schema_version")
        if len(fp)!=64: reasons.append("push_execution_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("push_execution_fingerprint_mismatch")
        if r.get("remote_name")!="origin": reasons.append("remote_name_must_be_origin")
        if r.get("remote_head_after_push")!=r.get("validated_commit_sha"):
            reasons.append("remote_head_after_push_mismatch")
        source=str(r.get("selected_source_kind") or "")
        rank=int(r.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1: reasons.append("verified_merge_source_rank_must_be_one")
            if r.get("merged_lineage_choice_preserved") is not True:
                reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0: reasons.append("verified_candidate_source_rank_must_be_zero")
            if r.get("merged_lineage_choice_preserved") is not False:
                reasons.append("candidate_choice_must_not_claim_merge_lineage")
        else: reasons.append("selected_source_kind_invalid")
        for k in (
            "selection_source_identity_preserved_through_push","local_head_reverified",
            "local_branch_reverified","remote_head_reverified_before_push",
            "non_force_ancestry_check_passed","exact_validated_sha_pushed",
            "remote_head_verified_after_push","push_performed",
        ):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("force_push_performed","merge_performed","promotion_performed","release_performed","branch_deleted"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def build(self,push_receipt,repository_validation,*,observed_remote_sha,component_version):
        r=dict(push_receipt or {}); e=dict(repository_validation or {})
        reasons=list(self._verify_push_receipt(r))
        pushed=str(r.get("validated_commit_sha") or "")
        observed=str(observed_remote_sha or "").strip()
        candidate=str(e.get("candidate_sha") or "").strip()
        status=str(e.get("status") or "").strip()
        conclusion=str(e.get("conclusion") or "").strip()
        run=int(e.get("validation_run") or 0)
        number=int(e.get("validation_number") or 0)
        if observed!=pushed: reasons.append("observed_remote_sha_mismatch")
        if candidate!=pushed: reasons.append("validation_candidate_sha_mismatch")
        if status!="completed": reasons.append("validation_status_must_be_completed")
        if conclusion!="success": reasons.append("validation_conclusion_must_be_success")
        if run<=0: reasons.append("validation_run_required")
        if number<=0: reasons.append("validation_number_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise MergedLineagePostPushVerificationGateError("|".join(reasons))
        d={
            "schema_version":1,"component_version":str(component_version),
            "decision_kind":"merged_lineage_post_push_verification_gate",
            "push_execution_fingerprint":r["push_execution_fingerprint"],
            "remote_name":"origin","target_branch":r["target_branch"],
            "pushed_commit_sha":pushed,"observed_remote_sha":observed,
            "selected_parent_sha":r["selected_parent_sha"],
            "selected_source_kind":r["selected_source_kind"],
            "selected_source_rank":int(r["selected_source_rank"]),
            "merged_lineage_choice_preserved":r["merged_lineage_choice_preserved"],
            "selection_source_identity_preserved_through_post_push_verification":True,
            "validation_candidate_sha":candidate,"validation_status":status,
            "validation_conclusion":conclusion,"validation_run":run,"validation_number":number,
            "remote_still_matches_pushed_sha":True,
            "repository_validation_matches_pushed_sha":True,
            "repository_validation_completed_success":True,
            "merge_preparation_permitted_next":True,
            "stable_promotion_permitted_next":False,
            "decision_advisory_only":True,
            "merge_performed":False,"promotion_performed":False,
            "release_performed":False,"push_performed":False,
        }
        d["post_push_verification_fingerprint"]=_h(_c(d)); return d

    @staticmethod
    def verify(d):
        d=dict(d or {}); reasons=[]
        fp=str(d.get("post_push_verification_fingerprint") or "")
        m=dict(d); m.pop("post_push_verification_fingerprint",None)
        if d.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("post_push_verification_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("post_push_verification_fingerprint_mismatch")
        if d.get("observed_remote_sha")!=d.get("pushed_commit_sha"):
            reasons.append("remote_sha_must_equal_pushed_commit")
        if d.get("validation_candidate_sha")!=d.get("pushed_commit_sha"):
            reasons.append("validation_sha_must_equal_pushed_commit")
        source=str(d.get("selected_source_kind") or "")
        rank=int(d.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1: reasons.append("verified_merge_source_rank_must_be_one")
            if d.get("merged_lineage_choice_preserved") is not True:
                reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0: reasons.append("verified_candidate_source_rank_must_be_zero")
        else: reasons.append("selected_source_kind_invalid")
        for k in (
            "selection_source_identity_preserved_through_post_push_verification",
            "remote_still_matches_pushed_sha","repository_validation_matches_pushed_sha",
            "repository_validation_completed_success","merge_preparation_permitted_next",
            "decision_advisory_only",
        ):
            if d.get(k) is not True: reasons.append(k+"_required")
        if d.get("stable_promotion_permitted_next") is not False:
            reasons.append("stable_promotion_must_remain_blocked")
        for k in ("merge_performed","promotion_performed","release_performed","push_performed"):
            if d.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
