from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json,re
class QuarantineAwareRecoveryPreparationError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class QuarantineAwareRecoveryPreparation:
    SAFE_STEP=re.compile(r"^[a-z0-9][a-z0-9.-]{2,79}$")
    @staticmethod
    def _verify_q(r):
        r=dict(r or {}); x=[]; fp=str(r.get("quarantine_fingerprint") or ""); m=dict(r); m.pop("quarantine_fingerprint",None)
        if r.get("schema_version")!=1:x.append("quarantine_schema_version")
        if len(fp)!=64:x.append("quarantine_fingerprint_missing")
        elif _h(_c(m))!=fp:x.append("quarantine_fingerprint_mismatch")
        stable=str(r.get("stable_parent_sha") or ""); child=str(r.get("failed_child_sha") or "")
        if len(stable)!=40:x.append("stable_parent_sha_required")
        if len(child)!=40:x.append("failed_child_sha_required")
        if stable==child and stable:x.append("failed_child_must_differ_from_stable_parent")
        if r.get("failure_conclusion")!="failure":x.append("failure_conclusion_must_be_failure")
        if r.get("failed_child_is_quarantined") is not True:x.append("failed_child_must_be_quarantined")
        if r.get("failed_child_may_be_parent") is not False:x.append("failed_child_parent_use_must_be_false")
        if r.get("failed_child_may_be_learning_evidence") is not True:x.append("learning_evidence_rule_required")
        if r.get("next_safe_parent_sha")!=stable:x.append("next_safe_parent_must_equal_stable_parent")
        return tuple(dict.fromkeys(x))
    def build(self,q,fact,*,recovery_step_id,component_version):
        q=dict(q or {}); fact=dict(fact or {}); x=list(self._verify_q(q)); stable=str(q.get("stable_parent_sha") or ""); failed=str(q.get("failed_child_sha") or ""); sid=str(recovery_step_id or "").strip()
        if not self.SAFE_STEP.fullmatch(sid):x.append("safe_recovery_step_id_required")
        if not str(component_version or "").strip():x.append("component_version_required")
        if str(fact.get("sha") or "")!=stable:x.append("stable_validation_sha_mismatch")
        if fact.get("status")!="completed":x.append("stable_validation_must_be_completed")
        if fact.get("conclusion")!="success":x.append("stable_validation_must_be_successful")
        run=int(fact.get("validation_run") or 0); num=int(fact.get("validation_number") or 0)
        if run<=0:x.append("stable_validation_run_required")
        if num<=0:x.append("stable_validation_number_required")
        failed_step=str(q.get("failed_step") or "").strip()
        if not failed_step:x.append("failed_step_required")
        x=tuple(dict.fromkeys(x))
        if x: raise QuarantineAwareRecoveryPreparationError("|".join(x))
        lid={"failed_child_sha":failed,"failed_validation_run":int(q.get("failed_validation_run") or 0),"failed_step":failed_step}
        out={"schema_version":1,"component_version":str(component_version),"source":"failed_child_ci_quarantine","quarantine_fingerprint":q["quarantine_fingerprint"],"stable_parent_sha":stable,"stable_parent_validation_run":run,"stable_parent_validation_number":num,"failed_child_sha":failed,"failed_child_branch":str(q.get("failed_child_branch") or ""),"failed_validation_run":int(q.get("failed_validation_run") or 0),"failed_validation_number":int(q.get("failed_validation_number") or 0),"failed_step":failed_step,"recovery_step_id":sid,"suggested_recovery_branch":"agent/"+sid.replace(".","-"),"recovery_branch_base_sha":stable,"failed_child_used_as_parent":False,"failed_child_used_as_learning_evidence":True,"learning_hook":{"lesson_kind":"failed_child_ci_step","failed_step":failed_step,"failed_child_sha":failed,"dedupe_key":_h(_c(lid)),"recommended_focus":"avoid repeating the failed validation pattern","advisory_only":True},"preparation_only":True,"branch_created":False,"files_modified":False,"commands_executed":False,"repository_writes_performed":False,"execution_authority":False,"file_modification_authority":False,"branch_creation_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
        out["recovery_preparation_fingerprint"]=_h(_c(out)); return out
    @staticmethod
    def verify(p):
        p=dict(p or {}); x=[]; fp=str(p.get("recovery_preparation_fingerprint") or ""); m=dict(p); m.pop("recovery_preparation_fingerprint",None)
        if p.get("schema_version")!=1:x.append("schema_version")
        if len(fp)!=64:x.append("recovery_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp:x.append("recovery_preparation_fingerprint_mismatch")
        stable=str(p.get("stable_parent_sha") or ""); failed=str(p.get("failed_child_sha") or "")
        if p.get("recovery_branch_base_sha")!=stable:x.append("recovery_base_must_equal_stable_parent")
        if p.get("failed_child_used_as_parent") is not False:x.append("failed_child_parent_use_must_be_false")
        if p.get("failed_child_used_as_learning_evidence") is not True:x.append("learning_evidence_rule_required")
        hook=dict(p.get("learning_hook") or {})
        if hook.get("failed_child_sha")!=failed:x.append("learning_hook_failed_child_mismatch")
        if hook.get("failed_step")!=p.get("failed_step"):x.append("learning_hook_failed_step_mismatch")
        if hook.get("advisory_only") is not True:x.append("learning_hook_must_be_advisory")
        if len(str(hook.get("dedupe_key") or ""))!=64:x.append("learning_hook_dedupe_key_required")
        if p.get("preparation_only") is not True:x.append("preparation_only_required")
        for k in ("branch_created","files_modified","commands_executed","repository_writes_performed","execution_authority","file_modification_authority","branch_creation_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if p.get(k) is not False:x.append(k+"_must_be_false")
        return Verification(not x,tuple(dict.fromkeys(x)))
