import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.quarantine_aware_recovery_preparation import QuarantineAwareRecoveryPreparation,QuarantineAwareRecoveryPreparationError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
STABLE="c6ad1c5b83b7c43f985d5d15b505ec701a797d58"; FAILED="15f745760e0041d12deed087564123efd24399d4"
def q():
 x={"schema_version":1,"component_version":"1.21.5.1","stable_parent_sha":STABLE,"failed_child_sha":FAILED,"failed_child_branch":"agent/cognitive-v1-21-6-review-bound-write-preparation","failed_validation_run":31943422741,"failed_validation_number":176,"failed_step":"Run ZoeOS regression smoke tests","failure_conclusion":"failure","failed_child_is_quarantined":True,"failed_child_may_be_parent":False,"failed_child_may_be_learning_evidence":True,"next_safe_parent_sha":STABLE}; x["quarantine_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); return x
FACT={"sha":STABLE,"status":"completed","conclusion":"success","validation_run":31946380973,"validation_number":177}
b=QuarantineAwareRecoveryPreparation(); p=b.build(q(),FACT,recovery_step_id="cognitive-v1.21.5.2-quarantine-aware-recovery",component_version="1.21.5.2")
assert b.verify(p).ok and p["recovery_branch_base_sha"]==STABLE and p["failed_child_used_as_parent"] is False and p["learning_hook"]["failed_step"]=="Run ZoeOS regression smoke tests"
assert b.build(q(),FACT,recovery_step_id="cognitive-v1.21.5.2-quarantine-aware-recovery",component_version="1.21.5.2")["recovery_preparation_fingerprint"]==p["recovery_preparation_fingerprint"]
bad=dict(FACT); bad["sha"]="9"*40
try:b.build(q(),bad,recovery_step_id="cognitive-v1.21.5.2-quarantine-aware-recovery",component_version="1.21.5.2");raise AssertionError
except QuarantineAwareRecoveryPreparationError as e:assert "stable_validation_sha_mismatch" in str(e)
bad=dict(FACT); bad["conclusion"]="failure"
try:b.build(q(),bad,recovery_step_id="cognitive-v1.21.5.2-quarantine-aware-recovery",component_version="1.21.5.2");raise AssertionError
except QuarantineAwareRecoveryPreparationError as e:assert "stable_validation_must_be_successful" in str(e)
bad=q();bad["failed_child_may_be_parent"]=True
try:b.build(bad,FACT,recovery_step_id="cognitive-v1.21.5.2-quarantine-aware-recovery",component_version="1.21.5.2");raise AssertionError
except QuarantineAwareRecoveryPreparationError as e:assert "quarantine_fingerprint_mismatch" in str(e)
try:b.build(q(),FACT,recovery_step_id="../danger",component_version="1.21.5.2");raise AssertionError
except QuarantineAwareRecoveryPreparationError as e:assert "safe_recovery_step_id_required" in str(e)
changed=dict(p);changed["recovery_branch_base_sha"]=FAILED
assert "recovery_preparation_fingerprint_mismatch" in b.verify(changed).reasons
parent=dict(p);parent["failed_child_used_as_parent"]=True;parent.pop("recovery_preparation_fingerprint");parent["recovery_preparation_fingerprint"]=hashlib.sha256(c(parent)).hexdigest();assert "failed_child_parent_use_must_be_false" in b.verify(parent).reasons
write=dict(p);write["repository_writes_performed"]=True;write.pop("recovery_preparation_fingerprint");write["recovery_preparation_fingerprint"]=hashlib.sha256(c(write)).hexdigest();assert "repository_writes_performed_must_be_false" in b.verify(write).reasons
hook=json.loads(json.dumps(p));hook["learning_hook"]["failed_step"]="Checkout";hook.pop("recovery_preparation_fingerprint");hook["recovery_preparation_fingerprint"]=hashlib.sha256(c(hook)).hexdigest();assert "learning_hook_failed_step_mismatch" in b.verify(hook).reasons
auth=dict(p);auth["merge_authority"]=True;auth.pop("recovery_preparation_fingerprint");auth["recovery_preparation_fingerprint"]=hashlib.sha256(c(auth)).hexdigest();assert "merge_authority_must_be_false" in b.verify(auth).reasons
print(json.dumps({"verified_stable_parent_is_recovery_base":"pass","failed_child_is_learning_only":"pass","recovery_preparation_is_deterministic":"pass","wrong_stable_validation_fact_rejected":"pass","failed_stable_validation_fact_rejected":"pass","tampered_quarantine_rejected":"pass","unsafe_recovery_step_id_rejected":"pass","failed_child_parent_use_rejected":"pass","false_repository_write_or_learning_drift_rejected":"pass","authority_escalation_rejected":"pass"},indent=2))
