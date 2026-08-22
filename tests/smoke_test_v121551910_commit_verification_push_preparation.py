import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.commit_verification_push_preparation import CommitVerificationPushPreparation,CommitVerificationPushPreparationError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
COMMIT="b50067c564763fc408386fe59b2e8d4ea651d3ac"; PARENT="fdbd9da245a980a8d884d4a03ef9b68ec7f37d0d"; BRANCH="agent/cognitive-v1-21-5-5-19-9-staging-bound-commit-executor"
def receipt():
 r={"schema_version":1,"component_version":"1.21.5.5.19.9","record_kind":"staging_bound_commit_execution_receipt","staging_execution_fingerprint":"a"*64,"commit_preparation_fingerprint":"b"*64,"branch_name":BRANCH,"parent_commit_sha":PARENT,"commit_sha":COMMIT,"commit_message":"x","committed_paths":["tests/a.py","zoeos_integration/a.py"],"committed_hashes":{"tests/a.py":"c"*64,"zoeos_integration/a.py":"d"*64},"exact_staged_set_reverified_before_commit":True,"exact_staged_hashes_reverified_before_commit":True,"exact_committed_path_set_verified":True,"index_clean_after_commit":True,"commit_created":True,"push_performed":False,"merge_performed":False,"promotion_performed":False,"remote_mutation_performed":False}
 r["commit_execution_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
def evidence(status="completed",conclusion="success",candidate=COMMIT): return {"candidate_sha":candidate,"status":status,"conclusion":conclusion,"validation_run":32074757722,"validation_number":213}
g=CommitVerificationPushPreparation(); p=g.build(receipt(),evidence(),remote_name="origin",target_branch=BRANCH,component_version="1.21.5.5.19.10")
assert g.verify(p).ok and p["push_permitted_next"] and not p["push_performed"]
p2=g.build(receipt(),evidence(),remote_name="origin",target_branch=BRANCH,component_version="1.21.5.5.19.10"); assert p2["push_preparation_fingerprint"]==p["push_preparation_fingerprint"]
for ev,needle in [(evidence(candidate="9"*40),"validation_candidate_sha_mismatch"),(evidence(status="in_progress",conclusion=""),"validation_status_must_be_completed"),(evidence(conclusion="failure"),"validation_conclusion_must_be_success")]:
 try: g.build(receipt(),ev,remote_name="origin",target_branch=BRANCH,component_version="1.21.5.5.19.10"); raise AssertionError
 except CommitVerificationPushPreparationError as e: assert needle in str(e)
try: g.build(receipt(),evidence(),remote_name="upstream",target_branch=BRANCH,component_version="1.21.5.5.19.10"); raise AssertionError
except CommitVerificationPushPreparationError as e: assert "remote_name_must_be_origin" in str(e)
try: g.build(receipt(),evidence(),remote_name="origin",target_branch="other",component_version="1.21.5.5.19.10"); raise AssertionError
except CommitVerificationPushPreparationError as e: assert "target_branch_must_match_commit_branch" in str(e)
bad=receipt(); bad["push_performed"]=True
try: g.build(bad,evidence(),remote_name="origin",target_branch=BRANCH,component_version="1.21.5.5.19.10"); raise AssertionError
except CommitVerificationPushPreparationError as e: assert "commit_execution_fingerprint_mismatch" in str(e)
changed=dict(p); changed["push_performed"]=True; assert "push_preparation_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(p); false["push_performed"]=True; false.pop("push_preparation_fingerprint"); false["push_preparation_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "push_performed_must_be_false" in g.verify(false).reasons
promoted=dict(p); promoted["promotion_performed"]=True; promoted.pop("push_preparation_fingerprint"); promoted["push_preparation_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest(); assert "promotion_performed_must_be_false" in g.verify(promoted).reasons
print(json.dumps({"exact_commit_success_validation_allows_push_preparation":"pass","preparation_is_deterministic":"pass","wrong_candidate_sha_rejected":"pass","pending_validation_rejected":"pass","failed_validation_rejected":"pass","wrong_remote_rejected":"pass","wrong_branch_rejected":"pass","tampered_commit_receipt_rejected":"pass","false_push_claim_rejected":"pass","false_promotion_claim_rejected":"pass"},indent=2))
