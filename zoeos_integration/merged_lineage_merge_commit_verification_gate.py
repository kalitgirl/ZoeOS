from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
class MergedLineageMergeCommitVerificationGateError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class MergedLineageMergeCommitVerificationGate:
    @staticmethod
    def _verify_receipt(r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("merge_execution_fingerprint") or ""); m=dict(r); m.pop("merge_execution_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("merge_receipt_schema_version")
        if len(fp)!=64: reasons.append("merge_execution_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("merge_execution_fingerprint_mismatch")
        source=str(r.get("selected_source_kind") or ""); rank=int(r.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1: reasons.append("verified_merge_source_rank_must_be_one")
            if r.get("merged_lineage_choice_preserved") is not True: reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0: reasons.append("verified_candidate_source_rank_must_be_zero")
            if r.get("merged_lineage_choice_preserved") is not False: reasons.append("candidate_choice_must_not_claim_merge_lineage")
        else: reasons.append("selected_source_kind_invalid")
        for k in ("expected_head_sha","base_sha","merge_commit_sha"):
            if len(str(r.get(k) or ""))!=40: reasons.append(k+"_required")
        for k in ("selection_source_identity_preserved_through_merge","fresh_pr_identity_reverified","expected_head_sha_enforced_at_merge","merge_performed","merge_commit_validation_required_next"):
            if r.get(k) is not True: reasons.append(k+"_required")
        if r.get("stable_promotion_permitted_next") is not False: reasons.append("stable_promotion_must_remain_blocked")
        for k in ("promotion_performed","release_performed","branch_deleted","force_ref_update_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    def build(self,receipt,evidence,*,component_version):
        r=dict(receipt or {}); e=dict(evidence or {}); reasons=list(self._verify_receipt(r))
        merge=str(r.get("merge_commit_sha") or ""); cand=str(e.get("candidate_sha") or ""); status=str(e.get("status") or ""); conclusion=str(e.get("conclusion") or ""); run=int(e.get("validation_run") or 0); number=int(e.get("validation_number") or 0)
        if cand!=merge: reasons.append("validation_candidate_sha_mismatch")
        if status!="completed": reasons.append("validation_status_must_be_completed")
        if conclusion!="success": reasons.append("validation_conclusion_must_be_success")
        if run<=0: reasons.append("validation_run_required")
        if number<=0: reasons.append("validation_number_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise MergedLineageMergeCommitVerificationGateError("|".join(reasons))
        d={"schema_version":1,"component_version":str(component_version),"decision_kind":"merged_lineage_merge_commit_verification_gate","merge_execution_fingerprint":r["merge_execution_fingerprint"],"repository_full_name":r["repository_full_name"],"pull_request_number":int(r["pull_request_number"]),"expected_head_sha":r["expected_head_sha"],"base_sha":r["base_sha"],"merge_commit_sha":merge,"selected_parent_sha":r["selected_parent_sha"],"selected_source_kind":r["selected_source_kind"],"selected_source_rank":int(r["selected_source_rank"]),"merged_lineage_choice_preserved":r["merged_lineage_choice_preserved"],"selection_source_identity_preserved_through_merge_commit_verification":True,"validation_candidate_sha":cand,"validation_status":status,"validation_conclusion":conclusion,"validation_run":run,"validation_number":number,"merge_commit_exact_sha_verified":True,"repository_validation_completed_success":True,"eligible_as_future_stable_parent":True,"stable_parent_requires_exact_merge_sha":True,"decision_advisory_only":True,"repository_action_performed":False,"promotion_performed":False,"release_performed":False,"branch_deleted":False}
        d["merge_commit_verification_fingerprint"]=_h(_c(d)); return d
    @staticmethod
    def verify(d):
        d=dict(d or {}); reasons=[]; fp=str(d.get("merge_commit_verification_fingerprint") or ""); m=dict(d); m.pop("merge_commit_verification_fingerprint",None)
        if d.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("merge_commit_verification_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("merge_commit_verification_fingerprint_mismatch")
        if d.get("validation_candidate_sha")!=d.get("merge_commit_sha"): reasons.append("validation_sha_must_equal_merge_commit")
        if d.get("validation_status")!="completed": reasons.append("validation_status_must_be_completed")
        if d.get("validation_conclusion")!="success": reasons.append("validation_conclusion_must_be_success")
        source=str(d.get("selected_source_kind") or ""); rank=int(d.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1: reasons.append("verified_merge_source_rank_must_be_one")
            if d.get("merged_lineage_choice_preserved") is not True: reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0: reasons.append("verified_candidate_source_rank_must_be_zero")
        else: reasons.append("selected_source_kind_invalid")
        for k in ("selection_source_identity_preserved_through_merge_commit_verification","merge_commit_exact_sha_verified","repository_validation_completed_success","eligible_as_future_stable_parent","stable_parent_requires_exact_merge_sha","decision_advisory_only"):
            if d.get(k) is not True: reasons.append(k+"_required")
        for k in ("repository_action_performed","promotion_performed","release_performed","branch_deleted"):
            if d.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
