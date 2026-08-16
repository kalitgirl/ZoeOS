import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.repository_action_receipt import RepositoryActionReceipt,RepositoryActionReceiptError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
SAFE="ff45f00437a9e195ac2d8e59719a5196127b11a3"
BRANCH="agent/cognitive-v1-21-4-repository-action-receipt"
def prep():
 p={'schema_version':1,'component_version':'1.21.3','source':'safe_baseline_selector','baseline_selection_fingerprint':'a'*64,
    'selected_parent_sha':SAFE,'selected_parent_validation_run':31938695521,'selected_parent_validation_number':172,
    'selected_parent_branch':'agent/cognitive-v1.21.3-safe-next-step-preparation','quarantined_candidate_shas':[],
    'failed_or_incomplete_candidates_are_learning_only':True,'step_id':'cognitive-v1.21.4-repository-action-receipt',
    'step_summary':'Prepare a repository action receipt.','expected_artifact_version':'1.21.4','suggested_branch_name':BRANCH,
    'branch_base_sha':SAFE,'branch_base_must_equal_selected_parent':True,'branch_creation_prepared':True,'branch_created':False,
    'preparation_only':True,'requires_explicit_repository_action':True,'execution_authority':False,'file_modification_authority':False,
    'branch_creation_authority':False,'staging_authority':False,'push_authority':False,'merge_authority':False,'promotion_authority':False,
    'claims_branch_created':False,'claims_files_modified':False,'claims_pushed':False,'claims_merged':False,'claims_promoted':False}
 p['next_step_preparation_fingerprint']=hashlib.sha256(c(p)).hexdigest(); return p

def obs(**kw):
 o={'action':'create_branch','success':True,'branch_name':BRANCH,'base_sha':SAFE,'head_sha':SAFE,'files_modified':False,'commits_created':False}
 o.update(kw); return o

b=RepositoryActionReceipt(); r=b.build(prep(),obs(),component_version='1.21.4')
assert b.verify(r).ok
assert r['branch_creation_observed'] is True and r['branch_head_matches_prepared_base'] is True
r2=b.build(prep(),obs(),component_version='1.21.4'); assert r2['dedupe_key']==r['dedupe_key']
for bad,key in [(obs(branch_name='agent/wrong'),'branch_name_mismatch'),(obs(base_sha='0'*40),'branch_base_sha_mismatch'),(obs(head_sha='0'*40),'created_branch_head_must_equal_prepared_base'),(obs(success=False),'branch_creation_success_required')]:
 try: b.build(prep(),bad,component_version='1.21.4'); raise AssertionError
 except RepositoryActionReceiptError as e: assert key in str(e)
changed=dict(r); changed['head_sha']='0'*40
assert 'repository_action_receipt_fingerprint_mismatch' in b.verify(changed).reasons
fake=dict(r); fake['files_modified']=True; fake.pop('repository_action_receipt_fingerprint'); fake['repository_action_receipt_fingerprint']=hashlib.sha256(c(fake)).hexdigest()
assert 'files_modified_must_be_false' in b.verify(fake).reasons
auth=dict(r); auth['merge_authority']=True; auth.pop('repository_action_receipt_fingerprint'); auth['repository_action_receipt_fingerprint']=hashlib.sha256(c(auth)).hexdigest()
assert 'merge_authority_must_be_false' in b.verify(auth).reasons
print(json.dumps({'valid_branch_creation_receipt':'pass','receipt_is_deterministic':'pass','wrong_branch_rejected':'pass','wrong_base_rejected':'pass','wrong_head_rejected':'pass','failed_action_rejected':'pass','receipt_tamper_detected':'pass','false_file_modification_claim_rejected':'pass','authority_escalation_rejected':'pass'},indent=2))