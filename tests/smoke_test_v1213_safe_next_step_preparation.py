import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.safe_next_step_preparation import SafeNextStepPreparation,SafeNextStepPreparationError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
SAFE="5e89e89861ba58871697d87293294024ec6bd600"; FAILED="384a95712c80e426e64e1fcf9653e58efb6d8fe6"
def decision():
 d={"schema_version":1,"component_version":"1.21.2","selected_parent_sha":SAFE,"selected_parent_validation_run":31938338403,"selected_parent_validation_number":169,"selected_parent_branch":"agent/cognitive-v1.21.2-safe-baseline-selector","candidate_facts":[{"sha":FAILED,"status":"completed","conclusion":"failure","quarantined":True,"eligible_as_verified_parent":False},{"sha":SAFE,"status":"completed","conclusion":"success","quarantined":False,"eligible_as_verified_parent":True}],"quarantined_candidate_shas":[FAILED],"failed_or_incomplete_candidates_are_learning_only":True}
 d["baseline_selection_fingerprint"]=hashlib.sha256(c(d)).hexdigest(); return d
b=SafeNextStepPreparation(); kw=dict(step_id="cognitive-v1.21.3-safe-next-step-preparation",step_summary="Prepare the next additive Zoe Cognitive Core step from the verified safe parent.",expected_artifact_version="1.21.3",component_version="1.21.3")
p=b.build(decision(),**kw)
assert b.verify(p).ok and p["branch_base_sha"]==SAFE and p["branch_created"] is False
assert p["suggested_branch_name"]=="agent/cognitive-v1-21-3-safe-next-step-preparation"
assert b.build(decision(),**kw)["next_step_preparation_fingerprint"]==p["next_step_preparation_fingerprint"]
bad=decision(); bad["selected_parent_sha"]=FAILED
try: b.build(bad,**kw); raise AssertionError
except SafeNextStepPreparationError as e: assert "baseline_selection_fingerprint_mismatch" in str(e)
try: b.build(decision(),step_id="../danger",step_summary="x",expected_artifact_version="1.21.3",component_version="1.21.3"); raise AssertionError
except SafeNextStepPreparationError as e: assert "safe_step_id_required" in str(e)
wrong=dict(p); wrong["branch_base_sha"]=FAILED; wrong.pop("next_step_preparation_fingerprint"); wrong["next_step_preparation_fingerprint"]=hashlib.sha256(c(wrong)).hexdigest(); assert "branch_base_must_equal_selected_parent" in b.verify(wrong).reasons
fake=dict(p); fake["branch_created"]=True; fake["claims_branch_created"]=True; fake.pop("next_step_preparation_fingerprint"); fake["next_step_preparation_fingerprint"]=hashlib.sha256(c(fake)).hexdigest(); v=b.verify(fake); assert "branch_created_must_be_false" in v.reasons and "claims_branch_created_must_be_false" in v.reasons
auth=dict(p); auth["branch_creation_authority"]=True; auth.pop("next_step_preparation_fingerprint"); auth["next_step_preparation_fingerprint"]=hashlib.sha256(c(auth)).hexdigest(); assert "branch_creation_authority_must_be_false" in b.verify(auth).reasons
q=dict(p); q["quarantined_candidate_shas"].append(SAFE); q.pop("next_step_preparation_fingerprint"); q["next_step_preparation_fingerprint"]=hashlib.sha256(c(q)).hexdigest(); assert "selected_parent_cannot_be_quarantined" in b.verify(q).reasons
print(json.dumps({"verified_safe_parent_becomes_branch_base":"pass","failed_candidate_remains_learning_only":"pass","preparation_is_deterministic":"pass","tampered_baseline_decision_rejected":"pass","unsafe_step_id_rejected":"pass","wrong_branch_base_rejected":"pass","fake_branch_creation_claim_rejected":"pass","branch_creation_authority_escalation_rejected":"pass","quarantined_parent_selection_rejected":"pass"},indent=2))
