from dataclasses import dataclass,asdict
import hashlib,json
class OutcomeIntakeBridgeError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def h(v): return hashlib.sha256(v).hexdigest()
class OutcomeIntakeBridge:
    def build(self,route,*,candidate_version,component_version):
        r=dict(route or {}); e=[]; fp=str(r.get("outcome_router_fingerprint") or ""); m=dict(r); m.pop("outcome_router_fingerprint",None)
        if len(fp)!=64 or h(c(m))!=fp:e.append("invalid_router_fingerprint")
        expected=("admit_candidate" if r.get("validation_status")=="completed" and r.get("validation_conclusion")=="success" else "quarantine_candidate" if r.get("validation_status")=="completed" else "hold_candidate")
        if r.get("route")!=expected:e.append("route_mismatch")
        if not str(candidate_version or "").strip():e.append("candidate_version_required")
        if not str(component_version or "").strip():e.append("component_version_required")
        if e: raise OutcomeIntakeBridgeError("|".join(dict.fromkeys(e)))
        kind=r["route"]; mapping={"admit_candidate":("verified_candidate_admission_intake",True,False,"prepare_verified_candidate_admission_record"),"quarantine_candidate":("failed_candidate_learning_intake",False,True,"prepare_failed_child_quarantine_record"),"hold_candidate":("candidate_hold_intake",False,False,"wait_for_exact_candidate_validation")}
        intake,eligible,learning,next_action=mapping[kind]
        out={"schema_version":1,"component_version":str(component_version),"outcome_router_fingerprint":fp,"verified_parent_sha":r["verified_parent_sha"],"candidate_sha":r["candidate_sha"],"candidate_version":str(candidate_version),"route":kind,"intake_kind":intake,"next_safe_action":next_action,"eligible_for_lineage_admission":eligible,"learning_evidence_only":learning,"mutation_performed":False,"repository_action_performed":False,"intake_evidence_only":True,"execution_authority":False,"file_modification_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
        out["outcome_intake_fingerprint"]=h(c(out)); return out
    @staticmethod
    def verify(o):
        o=dict(o or {}); e=[]; fp=str(o.get("outcome_intake_fingerprint") or ""); m=dict(o); m.pop("outcome_intake_fingerprint",None)
        if len(fp)!=64 or h(c(m))!=fp:e.append("outcome_intake_fingerprint_mismatch")
        kinds={"admit_candidate":"verified_candidate_admission_intake","quarantine_candidate":"failed_candidate_learning_intake","hold_candidate":"candidate_hold_intake"}; route=o.get("route")
        if o.get("intake_kind")!=kinds.get(route):e.append("intake_kind_mismatch")
        if o.get("eligible_for_lineage_admission") is not (route=="admit_candidate"):e.append("lineage_admission_false_claim")
        if o.get("learning_evidence_only") is not (route=="quarantine_candidate"):e.append("learning_evidence_false_claim")
        for k in ("mutation_performed","repository_action_performed","execution_authority","file_modification_authority","push_authority","merge_authority","promotion_authority"):
            if o.get(k) is not False:e.append(k+"_must_be_false")
        if o.get("intake_evidence_only") is not True:e.append("intake_evidence_only_required")
        return Verification(not e,tuple(dict.fromkeys(e)))
