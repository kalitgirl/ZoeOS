import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.verified_merge_stable_parent_adapter import VerifiedMergeStableParentAdapter,VerifiedMergeStableParentAdapterError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
MERGE="c"*40
def decision():
 d={"schema_version":1,"component_version":"1.21.5.5.19.15","decision_kind":"merge_commit_verification_gate","merge_execution_fingerprint":"a"*64,"repository_full_name":"kalitgirl/ZoeOS","pull_request_number":153,"expected_head_sha":"b4af4e7fd8b79a589777f2aa33eac6284afa798b","base_sha":"d49b7212044c080732df7105be846f28782ba679","merge_commit_sha":MERGE,"validation_candidate_sha":MERGE,"validation_status":"completed","validation_conclusion":"success","validation_run":32097797021,"validation_number":219,"merge_commit_exact_sha_verified":True,"repository_validation_completed_success":True,"eligible_as_future_stable_parent":True,"stable_parent_requires_exact_merge_sha":True,"decision_advisory_only":True,"repository_action_performed":False,"promotion_performed":False,"release_performed":False,"branch_deleted":False}
 d["merge_commit_verification_fingerprint"]=hashlib.sha256(c(d)).hexdigest(); return d
a=VerifiedMergeStableParentAdapter(); g=a.adapt(decision(),component_version="1.21.5.5.19.16")
assert a.verify(g).ok and g["candidate_sha"]==MERGE and g["source_kind"]=="verified_merge_commit"
assert a.adapt(decision(),component_version="1.21.5.5.19.16")["repository_verification_guard_fingerprint"]==g["repository_verification_guard_fingerprint"]
for mutate,needle in [(lambda d:d.update(validation_conclusion="failure"),"merge_commit_verification_fingerprint_mismatch"),(lambda d:d.update(eligible_as_future_stable_parent=False),"merge_commit_verification_fingerprint_mismatch"),(lambda d:d.update(validation_candidate_sha="9"*40),"merge_commit_verification_fingerprint_mismatch")]:
 d=decision(); mutate(d)
 try:a.adapt(d,component_version="1.21.5.5.19.16");raise AssertionError
 except VerifiedMergeStableParentAdapterError as e: assert needle in str(e)
changed=dict(g); changed["eligible_as_stable_parent"]=False
assert "repository_verification_guard_fingerprint_mismatch" in a.verify(changed).reasons
false=dict(g); false["promotion_performed"]=True; false.pop("repository_verification_guard_fingerprint"); false["repository_verification_guard_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "promotion_performed_must_be_false" in a.verify(false).reasons
wrong=dict(g); wrong["source_kind"]="unverified_candidate"; wrong.pop("repository_verification_guard_fingerprint"); wrong["repository_verification_guard_fingerprint"]=hashlib.sha256(c(wrong)).hexdigest()
assert "source_kind_mismatch" in a.verify(wrong).reasons
print(json.dumps({"verified_merge_decision_adapts_to_stable_parent_guard":"pass","adaptation_is_deterministic":"pass","tampered_merge_decision_rejected":"pass","ineligible_merge_decision_rejected":"pass","wrong_merge_validation_sha_rejected":"pass","guard_tamper_detected":"pass","false_promotion_claim_rejected":"pass","wrong_source_kind_rejected":"pass"},indent=2))
