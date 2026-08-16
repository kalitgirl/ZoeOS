import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.outcome_intake_bridge import *
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def route(kind):
 s,co=("completed","success") if kind=="admit_candidate" else (("completed","failure") if kind=="quarantine_candidate" else ("in_progress","")); r={"verified_parent_sha":"d00f5f26c5fc8ec5a68e7884ada13090f6f5b96c","candidate_sha":"9"*40,"validation_status":s,"validation_conclusion":co,"route":kind}; r["outcome_router_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
b=OutcomeIntakeBridge(); a=b.build(route("admit_candidate"),candidate_version="future",component_version="1.21.5.5.4"); q=b.build(route("quarantine_candidate"),candidate_version="future",component_version="1.21.5.5.4"); w=b.build(route("hold_candidate"),candidate_version="future",component_version="1.21.5.5.4")
assert b.verify(a).ok and a["eligible_for_lineage_admission"] is True
assert b.verify(q).ok and q["learning_evidence_only"] is True
assert b.verify(w).ok and w["intake_kind"]=="candidate_hold_intake"
assert b.build(route("admit_candidate"),candidate_version="future",component_version="1.21.5.5.4")["outcome_intake_fingerprint"]==a["outcome_intake_fingerprint"]
bad=route("admit_candidate"); bad["route"]="quarantine_candidate"
try: b.build(bad,candidate_version="future",component_version="1.21.5.5.4"); raise AssertionError
except OutcomeIntakeBridgeError: pass
x=dict(q); x["eligible_for_lineage_admission"]=True; assert "outcome_intake_fingerprint_mismatch" in b.verify(x).reasons
x=dict(q); x["eligible_for_lineage_admission"]=True; x.pop("outcome_intake_fingerprint"); x["outcome_intake_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "lineage_admission_false_claim" in b.verify(x).reasons
x=dict(a); x["mutation_performed"]=True; x.pop("outcome_intake_fingerprint"); x["outcome_intake_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "mutation_performed_must_be_false" in b.verify(x).reasons
x=dict(a); x["promotion_authority"]=True; x.pop("outcome_intake_fingerprint"); x["outcome_intake_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "promotion_authority_must_be_false" in b.verify(x).reasons
print(json.dumps({"success_to_admission":"pass","failure_to_learning":"pass","incomplete_to_hold":"pass","deterministic":"pass","tampered_router_rejected":"pass","tamper_detected":"pass","false_lineage_claim_rejected":"pass","false_mutation_rejected":"pass","authority_escalation_rejected":"pass"},indent=2))
