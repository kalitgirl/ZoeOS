from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class ExpectedHeadMergeExecutorError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _h(v):
    return hashlib.sha256(v).hexdigest()

class ExpectedHeadMergeExecutor:
    @staticmethod
    def _verify_preparation(p):
        p=dict(p or {}); reasons=[]
        fp=str(p.get("merge_preparation_fingerprint") or "")
        m=dict(p); m.pop("merge_preparation_fingerprint", None)
        if p.get("schema_version") != 1: reasons.append("merge_preparation_schema_version")
        if len(fp) != 64: reasons.append("merge_preparation_fingerprint_missing")
        elif _h(_c(m)) != fp: reasons.append("merge_preparation_fingerprint_mismatch")
        if len(str(p.get("head_sha") or "")) != 40: reasons.append("head_sha_required")
        if len(str(p.get("base_sha") or "")) != 40: reasons.append("base_sha_required")
        if int(p.get("pull_request_number") or 0) <= 0: reasons.append("pull_request_number_required")
        for key in ("exact_validated_head_verified","exact_verified_base_verified","pull_request_open_unmerged_mergeable","pull_request_remains_draft","merge_permitted_next","merge_requires_expected_head_sha","preparation_only"):
            if p.get(key) is not True: reasons.append(key+"_required")
        if p.get("stable_promotion_permitted_next") is not False: reasons.append("stable_promotion_must_remain_blocked")
        for key in ("merge_performed","promotion_performed","release_performed","push_performed","branch_deleted"):
            if p.get(key) is not False: reasons.append(key+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _verify_fresh_pr(prep, pr):
        reasons=[]
        if int(pr.get("number") or 0) != int(prep.get("pull_request_number") or 0): reasons.append("fresh_pr_number_mismatch")
        if pr.get("state") != "open": reasons.append("fresh_pr_must_be_open")
        if pr.get("merged") is not False: reasons.append("fresh_pr_must_be_unmerged")
        if pr.get("mergeable") is not True: reasons.append("fresh_pr_must_be_mergeable")
        if pr.get("draft") is not True: reasons.append("fresh_pr_must_remain_draft")
        if str(pr.get("head_sha") or "") != str(prep.get("head_sha") or ""): reasons.append("fresh_pr_head_sha_mismatch")
        if str(pr.get("head") or "") != str(prep.get("head_branch") or ""): reasons.append("fresh_pr_head_branch_mismatch")
        if str(pr.get("base_sha") or "") != str(prep.get("base_sha") or ""): reasons.append("fresh_pr_base_sha_mismatch")
        if str(pr.get("base") or "") != str(prep.get("base_branch") or ""): reasons.append("fresh_pr_base_branch_mismatch")
        return tuple(dict.fromkeys(reasons))

    def execute(self, merge_preparation, fresh_pull_request, merge_adapter, *, repository_full_name, merge_method="merge", component_version):
        prep=dict(merge_preparation or {}); pr=dict(fresh_pull_request or {})
        reasons=list(self._verify_preparation(prep)); reasons.extend(self._verify_fresh_pr(prep,pr))
        repo=str(repository_full_name or "").strip()
        if "/" not in repo: reasons.append("repository_full_name_required")
        if merge_method not in {"merge","squash","rebase"}: reasons.append("merge_method_invalid")
        if not callable(merge_adapter): reasons.append("merge_adapter_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise ExpectedHeadMergeExecutorError("|".join(reasons))
        expected_head=str(prep["head_sha"])
        result=dict(merge_adapter(repository_full_name=repo,pr_number=int(prep["pull_request_number"]),merge_method=merge_method,expected_head_sha=expected_head) or {})
        if result.get("merged") is not True: raise ExpectedHeadMergeExecutorError("merge_adapter_did_not_confirm_merge")
        merge_sha=str(result.get("sha") or "")
        if len(merge_sha) != 40: raise ExpectedHeadMergeExecutorError("merge_commit_sha_required")
        receipt={"schema_version":1,"component_version":str(component_version),"record_kind":"expected_head_merge_execution_receipt","merge_preparation_fingerprint":prep["merge_preparation_fingerprint"],"repository_full_name":repo,"pull_request_number":int(prep["pull_request_number"]),"head_branch":prep["head_branch"],"expected_head_sha":expected_head,"base_branch":prep["base_branch"],"base_sha":prep["base_sha"],"merge_method":merge_method,"merge_commit_sha":merge_sha,"fresh_pr_identity_reverified":True,"expected_head_sha_enforced_at_merge":True,"merge_performed":True,"stable_promotion_permitted_next":False,"merge_commit_validation_required_next":True,"promotion_performed":False,"release_performed":False,"branch_deleted":False,"force_ref_update_performed":False}
        receipt["merge_execution_fingerprint"]=_h(_c(receipt)); return receipt

    @staticmethod
    def verify_receipt(r):
        r=dict(r or {}); reasons=[]
        fp=str(r.get("merge_execution_fingerprint") or "")
        m=dict(r); m.pop("merge_execution_fingerprint", None)
        if r.get("schema_version") != 1: reasons.append("schema_version")
        if len(fp) != 64: reasons.append("merge_execution_fingerprint_missing")
        elif _h(_c(m)) != fp: reasons.append("merge_execution_fingerprint_mismatch")
        for key in ("expected_head_sha","base_sha","merge_commit_sha"):
            if len(str(r.get(key) or "")) != 40: reasons.append(key+"_required")
        for key in ("fresh_pr_identity_reverified","expected_head_sha_enforced_at_merge","merge_performed","merge_commit_validation_required_next"):
            if r.get(key) is not True: reasons.append(key+"_required")
        if r.get("stable_promotion_permitted_next") is not False: reasons.append("stable_promotion_must_remain_blocked")
        for key in ("promotion_performed","release_performed","branch_deleted","force_ref_update_performed"):
            if r.get(key) is not False: reasons.append(key+"_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
