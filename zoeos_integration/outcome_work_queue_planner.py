from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
from .outcome_intake_bridge import OutcomeIntakeBridge
class OutcomeWorkQueuePlannerError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class OutcomeWorkQueuePlanner:
    ROUTES={
        "verified_candidate_admission_intake":("prepare_stable_lineage_admission","normal",True),
        "failed_candidate_learning_intake":("prepare_failed_candidate_quarantine","high",True),
        "candidate_hold_intake":("recheck_exact_candidate_validation","low",False),
    }
    def build(self,intake,*,component_version):
        i=dict(intake or {}); reasons=list(OutcomeIntakeBridge.verify(i).reasons)
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        kind=str(i.get("intake_kind") or "")
        if kind not in self.ROUTES: reasons.append("unsupported_intake_kind")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise OutcomeWorkQueuePlannerError("|".join(reasons))
        task,priority,consumes=self.ROUTES[kind]
        identity={"outcome_intake_fingerprint":i["outcome_intake_fingerprint"],"task":task,"candidate_sha":i["candidate_sha"],"verified_parent_sha":i["verified_parent_sha"]}
        item={"schema_version":1,"component_version":str(component_version),"source":"outcome_intake_bridge","outcome_intake_fingerprint":i["outcome_intake_fingerprint"],"candidate_sha":i["candidate_sha"],"candidate_version":str(i.get("candidate_version") or ""),"candidate_branch":str(i.get("candidate_branch") or ""),"verified_parent_sha":i["verified_parent_sha"],"validation_status":str(i.get("validation_status") or ""),"validation_conclusion":str(i.get("validation_conclusion") or ""),"validation_run":int(i.get("validation_run") or 0),"validation_number":int(i.get("validation_number") or 0),"failed_step":str(i.get("failed_step") or ""),"intake_kind":kind,"work_item_kind":task,"priority":priority,"consumes_validation_evidence":consumes,"work_item_state":"prepared","commands":[],"write_actions":[],"mutation_performed":False,"repository_action_performed":False,"lineage_mutation_performed":False,"work_item_is_advisory_only":True,"dedupe_key":_h(_c(identity)),"execution_authority":False,"file_modification_authority":False,"branch_creation_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
        item["work_queue_fingerprint"]=_h(_c(item)); return item
    @staticmethod
    def verify(w):
        w=dict(w or {}); r=[]; fp=str(w.get("work_queue_fingerprint") or ""); m=dict(w); m.pop("work_queue_fingerprint",None)
        if w.get("schema_version")!=1:r.append("schema_version")
        if len(fp)!=64:r.append("work_queue_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("work_queue_fingerprint_mismatch")
        expected={"verified_candidate_admission_intake":"prepare_stable_lineage_admission","failed_candidate_learning_intake":"prepare_failed_candidate_quarantine","candidate_hold_intake":"recheck_exact_candidate_validation"}.get(w.get("intake_kind"))
        if w.get("work_item_kind")!=expected:r.append("work_item_kind_mismatch")
        if w.get("work_item_state")!="prepared":r.append("work_item_state_must_be_prepared")
        if w.get("commands"):r.append("commands_must_be_empty")
        if w.get("write_actions"):r.append("write_actions_must_be_empty")
        for k in ("mutation_performed","repository_action_performed","lineage_mutation_performed"):
            if w.get(k) is not False:r.append(k+"_must_be_false")
        if w.get("work_item_is_advisory_only") is not True:r.append("work_item_must_be_advisory")
        for k in ("execution_authority","file_modification_authority","branch_creation_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if w.get(k) is not False:r.append(k+"_must_be_false")
        return Verification(not r,tuple(dict.fromkeys(r)))
