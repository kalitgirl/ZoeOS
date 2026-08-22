import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.execution_bound_commit_preparation import ExecutionBoundCommitPreparation,ExecutionBoundCommitPreparationError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
A="zoeos_integration/new_alpha.py"; B="tests/test_new_alpha.py"; HA=hashlib.sha256(b"alpha\n").hexdigest(); HB=hashlib.sha256(b"beta\n").hexdigest()
def receipt():
 r={"schema_version":1,"component_version":"1.21.5.5.19.6","record_kind":"hash_bound_create_only_execution_receipt","file_write_preparation_fingerprint":"a"*64,"branch_action_receipt_fingerprint":"b"*64,"branch_name":"agent/example","selected_parent_sha":"6199046183df4103e93f4bf0d92573f0975ae9d8","write_count":2,"written_paths":[A,B],"written_hashes":{A:HA,B:HB},"all_targets_were_absent_before_write":True,"all_content_hashes_matched_before_write":True,"all_post_write_hashes_verified":True,"atomic_file_replacement_used":True,"workspace_only_file_mutation":True,"repository_action_performed":False,"git_command_executed":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
 r["file_write_execution_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
def obs(): return [{"path":A,"status":"added","sha256":HA},{"path":B,"status":"added","sha256":HB}]
g=ExecutionBoundCommitPreparation(); p=g.build(receipt(),obs(),commit_message="add execution-bound commit preparation",component_version="1.21.5.5.19.7")
assert g.verify(p).ok and p["staging_permitted_next"] is True and p["staging_performed"] is False
assert g.build(receipt(),obs(),commit_message="add execution-bound commit preparation",component_version="1.21.5.5.19.7")["commit_preparation_fingerprint"]==p["commit_preparation_fingerprint"]
for kind,data,needle in [("missing",obs()[:1],"observed_change_set_mismatch"),("extra",obs()+[{"path":"tests/extra.py","status":"added","sha256":"9"*64}],"observed_change_set_mismatch")]:
 try: g.build(receipt(),data,commit_message="x",component_version="1.21.5.5.19.7"); raise AssertionError
 except ExecutionBoundCommitPreparationError as e: assert needle in str(e)
wrong=obs(); wrong[0]["sha256"]="9"*64
try: g.build(receipt(),wrong,commit_message="x",component_version="1.21.5.5.19.7"); raise AssertionError
except ExecutionBoundCommitPreparationError as e: assert "observed_hash_mismatch" in str(e)
modified=obs(); modified[0]["status"]="modified"
try: g.build(receipt(),modified,commit_message="x",component_version="1.21.5.5.19.7"); raise AssertionError
except ExecutionBoundCommitPreparationError as e: assert "only_added_changes_allowed" in str(e)
bad=receipt(); bad["push_performed"]=True
try: g.build(bad,obs(),commit_message="x",component_version="1.21.5.5.19.7"); raise AssertionError
except ExecutionBoundCommitPreparationError as e: assert "file_write_execution_fingerprint_mismatch" in str(e)
changed=dict(p); changed["commit_created"]=True
assert "commit_preparation_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(p); false["staging_performed"]=True; false.pop("commit_preparation_fingerprint"); false["commit_preparation_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "staging_performed_must_be_false" in g.verify(false).reasons
promoted=dict(p); promoted["promotion_performed"]=True; promoted.pop("commit_preparation_fingerprint"); promoted["commit_preparation_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in g.verify(promoted).reasons
print(json.dumps({"exact_observed_change_set_allows_commit_preparation":"pass","preparation_is_deterministic":"pass","missing_change_rejected":"pass","extra_change_rejected":"pass","changed_hash_mismatch_rejected":"pass","non_added_change_rejected":"pass","tampered_execution_receipt_rejected":"pass","preparation_tamper_detected":"pass","false_staging_claim_rejected":"pass","false_promotion_claim_rejected":"pass"},indent=2))
