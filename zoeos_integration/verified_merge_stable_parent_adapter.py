from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
class VerifiedMergeStableParentAdapterError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class VerifiedMergeStableParentAdapter:
    @staticmethod
    def _verify_merge_decision(d):
        d=dict(d or {}); r=[]; fp=str(d.get("merge_commit_verification_fingerprint") or ""); m=dict(d); m.pop("merge_commit_verification_fingerprint",None)
        if d.get("schema_version")!=1:r.append("merge_decision_schema_version")
        if len(fp)!=64:r.append("merge_commit_verification_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("merge_commit_verification_fingerprint_mismatch")
        if d.get("validation_candidate_sha")!=d.get("merge_commit_sha"):r.append("validation_sha_must_equal_merge_commit")
        if d.get("validation_status")!="completed":r.append("validation_status_must_be_completed")
        if d.get("validation_conclusion")!="success":r.append("validation_conclusion_must_be_success")
        for k in ("merge_commit_exact_sha_verified","repository_validation_completed_success","eligible_as_future_stable_parent","stable_parent_requires_exact_merge_sha","decision_advisory_only"):
            if d.get(k) is not True:r.append(k+"_required")
        for k in ("repository_action_performed","promotion_performed","release_performed","branch_deleted"):
            if d.get(k) is not False:r.append(k+"_must_be_false")
        return tuple(dict.fromkeys(r))
    def adapt(self,merge_decision,*,component_version):
        d=dict(merge_decision or {}); r=list(self._verify_merge_decision(d)); sha=str(d.get("merge_commit_sha") or ""); run=int(d.get("validation_run") or 0); num=int(d.get("validation_number") or 0)
        if len(sha)!=40:r.append("merge_commit_sha_required")
        if run<=0:r.append("validation_run_required")
        if num<=0:r.append("validation_number_required")
        if not str(component_version or "").strip():r.append("component_version_required")
        r=tuple(dict.fromkeys(r))
        if r: raise VerifiedMergeStableParentAdapterError("|".join(r))
        g={"schema_version":1,"component_version":str(component_version),"decision_kind":"repository_verification_state_guard","candidate_sha":sha,"status":"completed","conclusion":"success","validation_run":run,"validation_number":num,"reported_status_count":1,"classification":"verified_stable","eligible_as_stable_parent":True,"next_safe_action":"eligible_as_stable_parent","missing_or_pending_is_not_success":True,"completed_non_success_is_not_success":True,"exact_sha_success_required":True,"decision_advisory_only":True,"repository_action_performed":False,"promotion_performed":False,"source_kind":"verified_merge_commit","source_merge_commit_verification_fingerprint":d["merge_commit_verification_fingerprint"],"source_pull_request_number":int(d.get("pull_request_number") or 0)}
        g["repository_verification_guard_fingerprint"]=_h(_c(g)); return g
    @staticmethod
    def verify(g):
        g=dict(g or {}); r=[]; fp=str(g.get("repository_verification_guard_fingerprint") or ""); m=dict(g); m.pop("repository_verification_guard_fingerprint",None)
        if g.get("schema_version")!=1:r.append("schema_version")
        if len(fp)!=64:r.append("repository_verification_guard_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("repository_verification_guard_fingerprint_mismatch")
        if g.get("status")!="completed":r.append("status_must_be_completed")
        if g.get("conclusion")!="success":r.append("conclusion_must_be_success")
        if g.get("classification")!="verified_stable":r.append("classification_must_be_verified_stable")
        if g.get("eligible_as_stable_parent") is not True:r.append("stable_parent_eligibility_required")
        if g.get("source_kind")!="verified_merge_commit":r.append("source_kind_mismatch")
        if len(str(g.get("source_merge_commit_verification_fingerprint") or ""))!=64:r.append("source_merge_verification_fingerprint_required")
        for k in ("missing_or_pending_is_not_success","completed_non_success_is_not_success","exact_sha_success_required","decision_advisory_only"):
            if g.get(k) is not True:r.append(k+"_required")
        for k in ("repository_action_performed","promotion_performed"):
            if g.get(k) is not False:r.append(k+"_must_be_false")
        return Verification(not r,tuple(dict.fromkeys(r)))
