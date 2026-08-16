import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.lineage_branch_action_receipt import LineageBranchActionReceipt,LineageBranchActionReceiptError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
BASE="594299524d739fe8b887b5c2ddf01182f8fcf90a"; BRANCH="agent/cognitive-v1-21-5-6-lineage-branch-action-receipt"
def prep():
 p={"schema_version":1,"component_version":"1.21.5.5","source":"lineage_aware_baseline_adapter","baseline_adapter_fingerprint":"a"*64,"lineage_snapshot_fingerprint":"b"*64,"selected_parent_sha":BASE,"selected_parent_version":"1.21.5.5","selected_parent_validation_run":31957635330,"selected_parent_validation_number":182,"failed_candidate_shas":["15f745760e0041d12deed087564123efd24399d4"],"step_id":"cognitive-v1.21.5.6-lineage-branch-action-receipt","step_summary":"Record a real repository branch creation from the verified lineage parent.","expected_artifact_version":"1.21.5.6","suggested_branch_name":BRANCH,"branch_base_sha":BASE,"branch_base_must_equal_selected_parent":True,"failed_candidates_learning_only":True,"preparation_only":True,"branch_created":False,"files_modified":False,"repository_writes_performed":False,"execution_authority":False,"file_modification_authority":False,"branch_creation_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
 p["next_step_preparation_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p
def obs(branch=BRANCH,base=BASE,head=BASE): return {"branch_name":branch,"base_sha":base,"head_sha":head,"action":"create_branch","success":True,"files_modified":False,"commits_created":False}
b=LineageBranchActionReceipt(); r=b.build(prep(),obs(),component_version="1.21.5.6")
assert b.verify(r).ok and r["head_sha"]==BASE and r["branch_creation_observed"] is True
r2=b.build(prep(),obs(),component_version="1.21.5.6"); assert r2["repository_action_receipt_fingerprint"]==r["repository_action_receipt_fingerprint"]
try:b.build(prep(),obs(branch="agent/other"),component_version="1.21.5.6");raise AssertionError
except LineageBranchActionReceiptError as e: assert "observed_branch_name_mismatch" in str(e)
try:b.build(prep(),obs(base="9"*40,head="9"*40),component_version="1.21.5.6");raise AssertionError
except LineageBranchActionReceiptError as e: assert "observed_base_sha_mismatch" in str(e)
try:b.build(prep(),obs(head="8"*40),component_version="1.21.5.6");raise AssertionError
except LineageBranchActionReceiptError as e: assert "initial_branch_head_must_equal_base_sha" in str(e)
bad=prep(); bad["selected_parent_sha"]="7"*40
try:b.build(bad,obs(),component_version="1.21.5.6");raise AssertionError
except LineageBranchActionReceiptError as e: assert "next_step_preparation_fingerprint_mismatch" in str(e)
changed=dict(r); changed["head_sha"]="6"*40; assert "repository_action_receipt_fingerprint_mismatch" in b.verify(changed).reasons
fw=dict(r); fw["files_modified"]=True; fw.pop("repository_action_receipt_fingerprint"); fw["repository_action_receipt_fingerprint"]=hashlib.sha256(c(fw)).hexdigest(); assert "files_modified_must_be_false" in b.verify(fw).reasons
a=dict(r); a["branch_creation_authority"]=True; a.pop("repository_action_receipt_fingerprint"); a["repository_action_receipt_fingerprint"]=hashlib.sha256(c(a)).hexdigest(); assert "branch_creation_authority_must_be_false" in b.verify(a).reasons
print(json.dumps({"exact_prepared_branch_action_is_receipted":"pass","receipt_is_deterministic":"pass","wrong_branch_name_rejected":"pass","wrong_base_sha_rejected":"pass","moved_initial_head_rejected":"pass","tampered_preparation_rejected":"pass","receipt_tamper_detected":"pass","false_write_claim_rejected":"pass","authority_escalation_rejected":"pass"},indent=2))
