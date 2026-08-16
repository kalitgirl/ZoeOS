import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.failed_child_ci_quarantine import FailedChildCIQuarantine,FailedChildCIQuarantineError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
S="8c08222639127aceb6c89b830ab7ed71c5166e9d"; F="15f745760e0041d12deed087564123efd24399d4"
b=FailedChildCIQuarantine(); kw=dict(stable_parent_sha=S,stable_parent_validation_run=31940734790,stable_parent_validation_number=175,failed_child_sha=F,failed_child_branch="agent/cognitive-v1-21-6-review-bound-write-preparation",failed_validation_run=31943422741,failed_validation_number=176,workflow_name="ZoeOS runtime validation",failed_step="Run ZoeOS regression smoke tests",component_version="1.21.5.1")
r=b.build(**kw); assert b.verify(r).ok and r["next_safe_parent_sha"]==S and r["failed_child_may_be_parent"] is False
r2=b.build(**kw); assert r2["dedupe_key"]==r["dedupe_key"] and r2["quarantine_fingerprint"]==r["quarantine_fingerprint"]
try: b.build(**(kw|{"failed_child_sha":S})); raise AssertionError
except FailedChildCIQuarantineError as e: assert "failed_child_must_differ_from_stable_parent" in str(e)
changed=dict(r); changed["failed_step"]="Checkout"; assert "quarantine_fingerprint_mismatch" in b.verify(changed).reasons
for key,val,reason in [("failed_child_is_stable",True,"failed_child_is_stable_must_be_false"),("failed_child_may_be_parent",True,"failed_child_parent_use_must_be_false"),("next_safe_parent_sha",F,"next_safe_parent_must_equal_stable_parent"),("claims_failed_child_promoted",True,"claims_failed_child_promoted_must_be_false"),("merge_authority",True,"merge_authority_must_be_false")]:
 x=dict(r); x[key]=val; x.pop("quarantine_fingerprint"); x["quarantine_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert reason in b.verify(x).reasons
print(json.dumps({"real_v1216_failure_is_quarantined":"pass","stable_v1215_parent_is_preserved":"pass","exact_replay_dedupes":"pass","same_parent_child_rejected":"pass","record_tamper_detected":"pass","false_stability_claim_rejected":"pass","failed_child_parent_use_rejected":"pass","next_parent_drift_rejected":"pass","false_promotion_claim_rejected":"pass","authority_escalation_rejected":"pass"},indent=2))
