import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.merge_commit_verification_gate import MergeCommitVerificationGate,MergeCommitVerificationGateError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
MERGE="c"*40
def receipt():
 r={"schema_version":1,"component_version":"1.21.5.5.19.14","record_kind":"expected_head_merge_execution_receipt","merge_preparation_fingerprint":"a"*64,
 "repository_full_name":"kalitgirl/ZoeOS","pull_request_number":152,"head_branch":"agent/example",
 "expected_head_sha":"d49b7212044c080732df7105be846f28782ba679","base_branch":"agent/parent",
 "base_sha":"7287d2ed2abebc29169ba54e97519215e7bbdbc2","merge_method":"merge","merge_commit_sha":MERGE,
 "fresh_pr_identity_reverified":True,"expected_head_sha_enforced_at_merge":True,"merge_performed":True,
 "stable_promotion_permitted_next":False,"merge_commit_validation_required_next":True,
 "promotion_performed":False,"release_performed":False,"branch_deleted":False,"force_ref_update_performed":False}
 r["merge_execution_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
def evidence(candidate=MERGE,status="completed",conclusion="success"):
 return {"candidate_sha":candidate,"status":status,"conclusion":conclusion,"validation_run":32099999999,"validation_number":219}
g=MergeCommitVerificationGate(); d=g.build(receipt(),evidence(),component_version="1.21.5.5.19.15")
assert g.verify(d).ok and d["eligible_as_future_stable_parent"] is True
assert g.build(receipt(),evidence(),component_version="1.21.5.5.19.15")["merge_commit_verification_fingerprint"]==d["merge_commit_verification_fingerprint"]
for ev,needle in [(evidence(candidate="9"*40),"validation_candidate_sha_mismatch"),(evidence(status="in_progress",conclusion=""),"validation_status_must_be_completed"),(evidence(conclusion="failure"),"validation_conclusion_must_be_success")]:
 try: g.build(receipt(),ev,component_version="1.21.5.5.19.15"); raise AssertionError
 except MergeCommitVerificationGateError as e: assert needle in str(e)
bad=receipt(); bad["promotion_performed"]=True
try: g.build(bad,evidence(),component_version="1.21.5.5.19.15"); raise AssertionError
except MergeCommitVerificationGateError as e: assert "merge_execution_fingerprint_mismatch" in str(e)
changed=dict(d); changed["eligible_as_future_stable_parent"]=False
assert "merge_commit_verification_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(d); false["promotion_performed"]=True; false.pop("merge_commit_verification_fingerprint"); false["merge_commit_verification_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "promotion_performed_must_be_false" in g.verify(false).reasons
deleted=dict(d); deleted["branch_deleted"]=True; deleted.pop("merge_commit_verification_fingerprint"); deleted["merge_commit_verification_fingerprint"]=hashlib.sha256(c(deleted)).hexdigest()
assert "branch_deleted_must_be_false" in g.verify(deleted).reasons
print(json.dumps({"exact_merge_commit_success_validation_allows_future_stable_parent":"pass","decision_is_deterministic":"pass","wrong_validation_sha_rejected":"pass","pending_validation_rejected":"pass","failed_validation_rejected":"pass","tampered_merge_receipt_rejected":"pass","decision_tamper_detected":"pass","false_promotion_claim_rejected":"pass","false_branch_deletion_claim_rejected":"pass"},indent=2))
