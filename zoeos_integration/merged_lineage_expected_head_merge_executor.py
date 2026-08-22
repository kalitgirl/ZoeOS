from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
class MergedLineageExpectedHeadMergeExecutorError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class MergedLineageExpectedHeadMergeExecutor:
    @staticmethod
    def _verify_preparation(p):
        p=dict(p or {}); reasons=[]
        fp=str(p.get("merge_preparation_fingerprint") or "")
        m=dict(p); m.pop("merge_preparation_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("merge_preparation_schema_version")
        if len(fp)!=64: reasons.append("merge_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("merge_preparation_fingerprint_mismatch")
        source=str(p.get("selected_source_kind") or ""); rank=int(p.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1: reasons.append("verified_merge_source_rank_must_be_one")
            if p.get("merged_lineage_choice_preserved") is not True: reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0: reasons.append("verified_candidate_source_rank_must_be_zero")
            if p.get("merged_lineage_choice_preserved") is not False: reasons.append("candidate_choice_must_not_claim_merge_lineage")
        else: reasons.append("selected_source_kind_invalid")
        for k in ("selection_source_identity_preserved_through_merge_preparation","exact_validated_head_verified","exact_verified_base_verified","pull_request_open_unmerged_mergeable","pull_request_remains_draft","merge_permitted_next","merge_requires_expected_head_sha","preparation_only"):
            if p.get(k) is not True: reasons.append(k+"_required")
        if p.get("stable_promotion_permitted_next") is not False: reasons.append("stable_promotion_must_remain_blocked")
        for k in ("merge_performed","promotion_performed","release_performed","push_performed","branch_deleted"):
            if p.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    @staticmethod
    def _verify_pr(p,pr):
        reasons=[]
        if int(pr.get("number") or 0)!=int(p.get("pull_request_number") or 0): reasons.append("fresh_pr_number_mismatch")
        if pr.get("state")!="open": reasons.append("fresh_pr_must_be_open")
        if pr.get("merged") is not False: reasons.append("fresh_pr_must_be_unmerged")
        if pr.get("draft") is not True: reasons.append("fresh_pr_must_remain_draft")
        if pr.get("mergeable") is not True: reasons.append("fresh_pr_must_be_mergeable")
        if str(pr.get("head_sha") or "")!=str(p.get("head_sha") or ""): reasons.append("fresh_pr_head_sha_mismatch")
        if str(pr.get("head") or "")!=str(p.get("head_branch") or ""): reasons.append("fresh_pr_head_branch_mismatch")
        if str(pr.get("base_sha") or "")!=str(p.get("base_sha") or ""): reasons.append("fresh_pr_base_sha_mismatch")
        if str(pr.get("base") or "")!=str(p.get("base_branch") or ""): reasons.append("fresh_pr_base_branch_mismatch")
        return tuple(dict.fromkeys(reasons))
    def execute(self,prep,pr,merge_adapter,*,repository_full_name,merge_method="merge",component_version):
        p=dict(prep or {}); q=dict(pr or {}); reasons=list(self._verify_preparation(p)); reasons.extend(self._verify_pr(p,q))
        if "/" not in str(repository_full_name or ""): reasons.append("repository_full_name_required")
        if merge_method not in {"merge","squash","rebase"}: reasons.append("merge_method_invalid")
        if not callable(merge_adapter): reasons.append("merge_adapter_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise MergedLineageExpectedHeadMergeExecutorError("|".join(reasons))
        result=dict(merge_adapter(repository_full_name=repository_full_name,pr_number=int(p["pull_request_number"]),merge_method=merge_method,expected_head_sha=p["head_sha"]) or {})
        if result.get("merged") is not True: raise MergedLineageExpectedHeadMergeExecutorError("merge_adapter_did_not_confirm_merge")
        merge_sha=str(result.get("sha") or "")
        if len(merge_sha)!=40: raise MergedLineageExpectedHeadMergeExecutorError("merge_commit_sha_required")
        r={"schema_version":1,"component_version":str(component_version),"record_kind":"merged_lineage_expected_head_merge_execution_receipt",
           "merge_preparation_fingerprint":p["merge_preparation_fingerprint"],"repository_full_name":repository_full_name,
           "pull_request_number":int(p["pull_request_number"]),"head_branch":p["head_branch"],"expected_head_sha":p["head_sha"],
           "base_branch":p["base_branch"],"base_sha":p["base_sha"],"selected_parent_sha":p["selected_parent_sha"],
           "selected_source_kind":p["selected_source_kind"],"selected_source_rank":int(p["selected_source_rank"]),
           "merged_lineage_choice_preserved":p["merged_lineage_choice_preserved"],"selection_source_identity_preserved_through_merge":True,
           "merge_method":merge_method,"merge_commit_sha":merge_sha,"fresh_pr_identity_reverified":True,
           "expected_head_sha_enforced_at_merge":True,"merge_performed":True,"stable_promotion_permitted_next":False,
           "merge_commit_validation_required_next":True,"promotion_performed":False,"release_performed":False,
           "branch_deleted":False,"force_ref_update_performed":False}
        r["merge_execution_fingerprint"]=_h(_c(r)); return r
    @staticmethod
    def verify_receipt(r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("merge_execution_fingerprint") or "")
        m=dict(r); m.pop("merge_execution_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("merge_execution_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("merge_execution_fingerprint_mismatch")
        source=str(r.get("selected_source_kind") or ""); rank=int(r.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1: reasons.append("verified_merge_source_rank_must_be_one")
            if r.get("merged_lineage_choice_preserved") is not True: reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0: reasons.append("verified_candidate_source_rank_must_be_zero")
        else: reasons.append("selected_source_kind_invalid")
        for k in ("expected_head_sha","base_sha","merge_commit_sha"):
            if len(str(r.get(k) or ""))!=40: reasons.append(k+"_required")
        for k in ("selection_source_identity_preserved_through_merge","fresh_pr_identity_reverified","expected_head_sha_enforced_at_merge","merge_performed","merge_commit_validation_required_next"):
            if r.get(k) is not True: reasons.append(k+"_required")
        if r.get("stable_promotion_permitted_next") is not False: reasons.append("stable_promotion_must_remain_blocked")
        for k in ("promotion_performed","release_performed","branch_deleted","force_ref_update_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
