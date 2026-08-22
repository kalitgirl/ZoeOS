from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json,re
class LineageBoundNextStepPreparationError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def h(v): return hashlib.sha256(v).hexdigest()
class LineageBoundNextStepPreparation:
    SAFE=re.compile(r"^[a-z0-9][a-z0-9.-]{2,79}$")
    def build(self,d,*,step_id,step_summary,expected_artifact_version,component_version):
        d=dict(d or {}); r=[]; fp=str(d.get("baseline_adapter_fingerprint") or ""); m=dict(d); m.pop("baseline_adapter_fingerprint",None)
        if len(fp)!=64 or h(c(m))!=fp:r.append("baseline_adapter_fingerprint_mismatch")
        parent=str(d.get("selected_parent_sha") or ""); failed=set(d.get("failed_candidate_shas") or [])
        if len(parent)!=40:r.append("selected_parent_sha_required")
        if parent in failed:r.append("selected_parent_cannot_be_failed_candidate")
        if d.get("failed_candidates_are_learning_only") is not True:r.append("failed_learning_only_rule_required")
        if d.get("failed_candidates_are_parent_ineligible") is not True:r.append("failed_parent_ineligible_rule_required")
        sid=str(step_id or '').strip(); summary=str(step_summary or '').strip(); ver=str(expected_artifact_version or '').strip()
        if not self.SAFE.fullmatch(sid):r.append("safe_step_id_required")
        if not summary:r.append("step_summary_required")
        if len(summary)>300:r.append("step_summary_too_long")
        if not ver:r.append("expected_artifact_version_required")
        if not str(component_version or '').strip():r.append("component_version_required")
        r=tuple(dict.fromkeys(r))
        if r: raise LineageBoundNextStepPreparationError('|'.join(r))
        p={"schema_version":1,"component_version":str(component_version),"source":"lineage_aware_baseline_adapter","baseline_adapter_fingerprint":fp,"lineage_snapshot_fingerprint":d["lineage_snapshot_fingerprint"],"selected_parent_sha":parent,"selected_parent_version":str(d.get("selected_parent_version") or ""),"selected_parent_validation_run":int(d.get("selected_parent_validation_run") or 0),"selected_parent_validation_number":int(d.get("selected_parent_validation_number") or 0),"failed_candidate_shas":sorted(failed),"step_id":sid,"step_summary":summary,"expected_artifact_version":ver,"suggested_branch_name":"agent/"+sid.replace('.', '-'),"branch_base_sha":parent,"branch_base_must_equal_selected_parent":True,"failed_candidates_learning_only":True,"preparation_only":True,"branch_created":False,"files_modified":False,"repository_writes_performed":False,"execution_authority":False,"file_modification_authority":False,"branch_creation_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
        p["next_step_preparation_fingerprint"]=h(c(p)); return p
    @staticmethod
    def verify(p):
        p=dict(p or {}); r=[]; fp=str(p.get("next_step_preparation_fingerprint") or ""); m=dict(p); m.pop("next_step_preparation_fingerprint",None)
        if len(fp)!=64 or h(c(m))!=fp:r.append("next_step_preparation_fingerprint_mismatch")
        parent=str(p.get("selected_parent_sha") or "")
        if p.get("branch_base_sha")!=parent:r.append("branch_base_must_equal_selected_parent")
        if parent in set(p.get("failed_candidate_shas") or []):r.append("selected_parent_cannot_be_failed_candidate")
        for k in ("branch_base_must_equal_selected_parent","failed_candidates_learning_only","preparation_only"):
            if p.get(k) is not True:r.append(k+"_required")
        for k in ("branch_created","files_modified","repository_writes_performed","execution_authority","file_modification_authority","branch_creation_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if p.get(k) is not False:r.append(k+"_must_be_false")
        return Verification(not r,tuple(dict.fromkeys(r)))
