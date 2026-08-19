from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
class RepositoryValidationObservationGateError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class RepositoryValidationObservationGate:
    @staticmethod
    def _verify_packet(p):
        p=dict(p or {}); reasons=[]; fp=str(p.get("orchestration_preparation_fingerprint") or ""); m=dict(p); m.pop("orchestration_preparation_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("packet_schema_version")
        if len(fp)!=64: reasons.append("orchestration_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("orchestration_preparation_fingerprint_mismatch")
        for k in ("repository_full_name","workflow_name","exact_head_sha","head_branch","base_branch"):
            if not str(p.get(k) or "").strip(): reasons.append(k+"_required")
        for k in ("validation_required_on_exact_head","validation_success_required_before_merge","pr_required","orchestration_preparation_only"):
            if p.get(k) is not True: reasons.append(k+"_required")
        for k in ("merge_permitted_by_packet","promotion_permitted_by_packet","release_permitted_by_packet","force_push_permitted","branch_deletion_permitted","network_action_performed","repository_action_performed","pr_created","workflow_triggered","merge_performed","promotion_performed"):
            if p.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    def observe(self,p,e,*,component_version):
        p=dict(p or {}); e=dict(e or {}); reasons=list(self._verify_packet(p))
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        if str(e.get("repository_full_name") or "")!=str(p.get("repository_full_name") or ""): reasons.append("repository_mismatch")
        if str(e.get("workflow_name") or "")!=str(p.get("workflow_name") or ""): reasons.append("workflow_mismatch")
        if str(e.get("head_sha") or "")!=str(p.get("exact_head_sha") or ""): reasons.append("exact_head_mismatch")
        if e.get("status")!="completed": reasons.append("validation_not_completed")
        conclusion=str(e.get("conclusion") or "")
        if conclusion not in {"success","failure"}: reasons.append("validation_conclusion_unsupported")
        if not isinstance(e.get("run_id"),int) or e["run_id"]<=0: reasons.append("validation_run_id_required")
        if not isinstance(e.get("run_number"),int) or e["run_number"]<=0: reasons.append("validation_run_number_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise RepositoryValidationObservationGateError("|".join(reasons))
        success=conclusion=="success"
        o={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_repository_validation_observation","orchestration_preparation_fingerprint":p["orchestration_preparation_fingerprint"],"repository_full_name":p["repository_full_name"],"workflow_name":p["workflow_name"],"exact_head_sha":p["exact_head_sha"],"head_branch":p["head_branch"],"base_branch":p["base_branch"],"validation_run_id":e["run_id"],"validation_run_number":e["run_number"],"validation_status":"completed","validation_conclusion":conclusion,"validation_succeeded":success,"evolution_outcome":"success" if success else "failure","evidence_quality":1.0,"lesson":"Exact-head repository validation passed; positive learning evidence." if success else "Exact-head repository validation failed; negative learning evidence.","next_safe_step":"Record verified success in the evolution journal." if success else "Record verified failure and prepare a smaller corrective proposal.","merge_authorized_by_observation":False,"promotion_authorized_by_observation":False,"journal_evidence_ready":True,"observation_only":True,"network_action_performed":False,"repository_action_performed":False,"pr_created":False,"workflow_triggered":False,"merge_performed":False,"promotion_performed":False}
        o["validation_observation_fingerprint"]=_h(_c(o)); return o
    @staticmethod
    def verify(o):
        o=dict(o or {}); reasons=[]; fp=str(o.get("validation_observation_fingerprint") or ""); m=dict(o); m.pop("validation_observation_fingerprint",None)
        if o.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("validation_observation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("validation_observation_fingerprint_mismatch")
        if o.get("validation_status")!="completed": reasons.append("validation_status_must_be_completed")
        if o.get("validation_conclusion") not in {"success","failure"}: reasons.append("validation_conclusion_invalid")
        if o.get("evolution_outcome") not in {"success","failure"}: reasons.append("evolution_outcome_invalid")
        for k in ("journal_evidence_ready","observation_only"):
            if o.get(k) is not True: reasons.append(k+"_required")
        for k in ("merge_authorized_by_observation","promotion_authorized_by_observation","network_action_performed","repository_action_performed","pr_created","workflow_triggered","merge_performed","promotion_performed"):
            if o.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
