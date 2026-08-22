from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
class FailedChildCIQuarantineError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class FailedChildCIQuarantine:
    def build(self,**kw):
        stable=str(kw.get("stable_parent_sha") or ""); child=str(kw.get("failed_child_sha") or ""); rs=[]
        if len(stable)!=40: rs.append("stable_parent_sha_required")
        if len(child)!=40: rs.append("failed_child_sha_required")
        if stable==child and stable: rs.append("failed_child_must_differ_from_stable_parent")
        for k in ("stable_parent_validation_run","stable_parent_validation_number","failed_validation_run","failed_validation_number"):
            if int(kw.get(k) or 0)<=0: rs.append(k+"_required")
        for k in ("failed_child_branch","workflow_name","failed_step","component_version"):
            if not str(kw.get(k) or "").strip(): rs.append(k+"_required")
        if rs: raise FailedChildCIQuarantineError("|".join(dict.fromkeys(rs)))
        identity={"stable_parent_sha":stable,"failed_child_sha":child,"failed_validation_run":int(kw["failed_validation_run"]),"failed_validation_number":int(kw["failed_validation_number"]),"workflow_name":str(kw["workflow_name"]),"failed_step":str(kw["failed_step"])}
        r={"schema_version":1,"component_version":str(kw["component_version"]),"record_kind":"failed_child_ci_quarantine","stable_parent_sha":stable,"stable_parent_validation_run":int(kw["stable_parent_validation_run"]),"stable_parent_validation_number":int(kw["stable_parent_validation_number"]),"failed_child_sha":child,"failed_child_branch":str(kw["failed_child_branch"]),"failed_validation_run":int(kw["failed_validation_run"]),"failed_validation_number":int(kw["failed_validation_number"]),"workflow_name":str(kw["workflow_name"]),"failed_step":str(kw["failed_step"]),"failure_conclusion":"failure","failed_child_is_stable":False,"failed_child_is_quarantined":True,"failed_child_may_be_parent":False,"failed_child_may_be_learning_evidence":True,"next_safe_parent_sha":stable,"next_safe_action":"continue_from_last_verified_stable_parent","next_safe_action_advisory_only":True,"dedupe_key":_h(_c(identity)),"execution_authority":False,"file_modification_authority":False,"branch_creation_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_files_modified":False,"claims_failed_child_promoted":False}
        r["quarantine_fingerprint"]=_h(_c(r)); return r
    @staticmethod
    def verify(r):
        r=dict(r or {}); rs=[]; fp=str(r.get("quarantine_fingerprint") or ""); m=dict(r); m.pop("quarantine_fingerprint",None)
        if r.get("schema_version")!=1: rs.append("schema_version")
        if len(fp)!=64: rs.append("quarantine_fingerprint_missing")
        elif _h(_c(m))!=fp: rs.append("quarantine_fingerprint_mismatch")
        stable=str(r.get("stable_parent_sha") or ""); child=str(r.get("failed_child_sha") or "")
        if r.get("failure_conclusion")!="failure": rs.append("failure_conclusion_must_be_failure")
        if r.get("failed_child_is_stable") is not False: rs.append("failed_child_is_stable_must_be_false")
        if r.get("failed_child_is_quarantined") is not True: rs.append("failed_child_is_quarantined_must_be_true")
        if r.get("failed_child_may_be_parent") is not False: rs.append("failed_child_parent_use_must_be_false")
        if r.get("failed_child_may_be_learning_evidence") is not True: rs.append("learning_evidence_rule_required")
        if r.get("next_safe_parent_sha")!=stable: rs.append("next_safe_parent_must_equal_stable_parent")
        identity={"stable_parent_sha":stable,"failed_child_sha":child,"failed_validation_run":int(r.get("failed_validation_run") or 0),"failed_validation_number":int(r.get("failed_validation_number") or 0),"workflow_name":str(r.get("workflow_name") or ""),"failed_step":str(r.get("failed_step") or "")}
        if len(str(r.get("dedupe_key") or ""))!=64 or _h(_c(identity))!=r.get("dedupe_key"): rs.append("dedupe_key_mismatch")
        for k in ("execution_authority","file_modification_authority","branch_creation_authority","staging_authority","push_authority","merge_authority","promotion_authority","claims_files_modified","claims_failed_child_promoted"):
            if r.get(k) is not False: rs.append(k+"_must_be_false")
        return Verification(not rs,tuple(dict.fromkeys(rs)))
