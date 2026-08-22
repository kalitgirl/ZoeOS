from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json
class PostPushBoundMergePreparationError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class PostPushBoundMergePreparation:
    @staticmethod
    def _verify_post_push(d):
        d=dict(d or {}); r=[]; fp=str(d.get("post_push_verification_fingerprint") or ""); m=dict(d); m.pop("post_push_verification_fingerprint",None)
        if d.get("schema_version")!=1:r.append("post_push_schema_version")
        if len(fp)!=64:r.append("post_push_verification_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("post_push_verification_fingerprint_mismatch")
        if d.get("observed_remote_sha")!=d.get("pushed_commit_sha"):r.append("remote_sha_must_equal_pushed_commit")
        if d.get("validation_candidate_sha")!=d.get("pushed_commit_sha"):r.append("validation_sha_must_equal_pushed_commit")
        if d.get("validation_status")!="completed":r.append("validation_status_must_be_completed")
        if d.get("validation_conclusion")!="success":r.append("validation_conclusion_must_be_success")
        for k in ("remote_still_matches_pushed_sha","repository_validation_matches_pushed_sha","repository_validation_completed_success","merge_preparation_permitted_next","decision_advisory_only"):
            if d.get(k) is not True:r.append(k+"_required")
        if d.get("stable_promotion_permitted_next") is not False:r.append("stable_promotion_must_remain_blocked")
        for k in ("merge_performed","promotion_performed","release_performed","push_performed"):
            if d.get(k) is not False:r.append(k+"_must_be_false")
        return tuple(dict.fromkeys(r))
    def build(self,post_push_decision,pull_request,*,intended_base_branch,intended_base_sha,component_version):
        d=dict(post_push_decision or {}); pr=dict(pull_request or {}); r=list(self._verify_post_push(d))
        head=str(d.get("pushed_commit_sha") or ""); hbranch=str(d.get("target_branch") or ""); bbranch=str(intended_base_branch or "").strip(); bsha=str(intended_base_sha or "").strip()
        if not str(component_version or "").strip():r.append("component_version_required")
        if not bbranch:r.append("intended_base_branch_required")
        if len(bsha)!=40:r.append("intended_base_sha_required")
        if int(pr.get("number") or 0)<=0:r.append("pull_request_number_required")
        if pr.get("state")!="open":r.append("pull_request_must_be_open")
        if pr.get("merged") is not False:r.append("pull_request_must_be_unmerged")
        if pr.get("draft") is not True:r.append("pull_request_must_remain_draft")
        if pr.get("mergeable") is not True:r.append("pull_request_must_be_mergeable")
        if str(pr.get("head_sha") or "")!=head:r.append("pull_request_head_sha_mismatch")
        if str(pr.get("head") or "")!=hbranch:r.append("pull_request_head_branch_mismatch")
        if str(pr.get("base") or "")!=bbranch:r.append("pull_request_base_branch_mismatch")
        if str(pr.get("base_sha") or "")!=bsha:r.append("pull_request_base_sha_mismatch")
        r=tuple(dict.fromkeys(r))
        if r: raise PostPushBoundMergePreparationError("|".join(r))
        ident={"post_push_verification_fingerprint":d["post_push_verification_fingerprint"],"pull_request_number":int(pr["number"]),"head_sha":head,"head_branch":hbranch,"base_sha":bsha,"base_branch":bbranch}
        out={"schema_version":1,"component_version":str(component_version),"record_kind":"post_push_bound_merge_preparation","post_push_verification_fingerprint":d["post_push_verification_fingerprint"],"pull_request_number":int(pr["number"]),"pull_request_url":str(pr.get("url") or ""),"head_branch":hbranch,"head_sha":head,"base_branch":bbranch,"base_sha":bsha,"validation_run":int(d.get("validation_run") or 0),"validation_number":int(d.get("validation_number") or 0),"exact_validated_head_verified":True,"exact_verified_base_verified":True,"pull_request_open_unmerged_mergeable":True,"pull_request_remains_draft":True,"merge_permitted_next":True,"merge_requires_expected_head_sha":True,"stable_promotion_permitted_next":False,"preparation_only":True,"merge_performed":False,"promotion_performed":False,"release_performed":False,"push_performed":False,"branch_deleted":False,"dedupe_key":_h(_c(ident))}
        out["merge_preparation_fingerprint"]=_h(_c(out)); return out
    @staticmethod
    def verify(p):
        p=dict(p or {}); r=[]; fp=str(p.get("merge_preparation_fingerprint") or ""); m=dict(p); m.pop("merge_preparation_fingerprint",None)
        if p.get("schema_version")!=1:r.append("schema_version")
        if len(fp)!=64:r.append("merge_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("merge_preparation_fingerprint_mismatch")
        for k in ("head_sha","base_sha"):
            if len(str(p.get(k) or ""))!=40:r.append(k+"_required")
        for k in ("head_branch","base_branch"):
            if not str(p.get(k) or ""):r.append(k+"_required")
        for k in ("exact_validated_head_verified","exact_verified_base_verified","pull_request_open_unmerged_mergeable","pull_request_remains_draft","merge_permitted_next","merge_requires_expected_head_sha","preparation_only"):
            if p.get(k) is not True:r.append(k+"_required")
        if p.get("stable_promotion_permitted_next") is not False:r.append("stable_promotion_must_remain_blocked")
        for k in ("merge_performed","promotion_performed","release_performed","push_performed","branch_deleted"):
            if p.get(k) is not False:r.append(k+"_must_be_false")
        return Verification(not r,tuple(dict.fromkeys(r)))
