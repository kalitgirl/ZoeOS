import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.merged_lineage_execution_bound_commit_preparation import MergedLineageExecutionBoundCommitPreparation,MergedLineageExecutionBoundCommitPreparationError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
A='zoeos_integration/new_alpha.py'; B='tests/test_new_alpha.py'; HA=hashlib.sha256(b'alpha\n').hexdigest(); HB=hashlib.sha256(b'beta\n').hexdigest()
def receipt():
 r={'schema_version':1,'component_version':'1.21.5.5.19.21','record_kind':'merged_lineage_hash_bound_create_execution_receipt','file_write_preparation_fingerprint':'a'*64,'branch_action_receipt_fingerprint':'b'*64,'branch_name':'agent/example','selected_parent_sha':'76ea86bef305cb36c55737b82ae78908adfff158','selected_source_kind':'verified_merge_commit','selected_source_rank':1,'merged_lineage_choice_preserved':True,'write_count':2,'written_paths':[A,B],'written_hashes':{A:HA,B:HB},'all_targets_were_absent_before_write':True,'all_content_hashes_matched_before_write':True,'all_post_write_hashes_verified':True,'atomic_file_replacement_used':True,'workspace_only_file_mutation':True,'selection_source_identity_preserved_through_execution':True,'repository_action_performed':False,'git_command_executed':False,'staging_performed':False,'commit_created':False,'push_performed':False,'merge_performed':False,'promotion_performed':False}; r['file_write_execution_fingerprint']=hashlib.sha256(c(r)).hexdigest(); return r
def observed(): return [{'path':A,'status':'added','sha256':HA},{'path':B,'status':'added','sha256':HB}]
g=MergedLineageExecutionBoundCommitPreparation(); p=g.build(receipt(),observed(),commit_message='add merged-lineage commit preparation',component_version='1.21.5.5.19.22'); assert g.verify(p).ok
assert p['selected_source_kind']=='verified_merge_commit' and p['selected_source_rank']==1 and p['staging_performed'] is False
assert g.build(receipt(),observed(),commit_message='add merged-lineage commit preparation',component_version='1.21.5.5.19.22')['commit_preparation_fingerprint']==p['commit_preparation_fingerprint']
try: g.build(receipt(),observed()[:1],commit_message='x',component_version='1.21.5.5.19.22'); raise AssertionError
except MergedLineageExecutionBoundCommitPreparationError as e: assert 'observed_change_set_mismatch' in str(e)
extra=observed()+[{'path':'tests/extra.py','status':'added','sha256':'9'*64}]
try: g.build(receipt(),extra,commit_message='x',component_version='1.21.5.5.19.22'); raise AssertionError
except MergedLineageExecutionBoundCommitPreparationError as e: assert 'observed_change_set_mismatch' in str(e)
wrong=observed(); wrong[0]['sha256']='9'*64
try: g.build(receipt(),wrong,commit_message='x',component_version='1.21.5.5.19.22'); raise AssertionError
except MergedLineageExecutionBoundCommitPreparationError as e: assert 'observed_hash_mismatch' in str(e)
modified=observed(); modified[0]['status']='modified'
try: g.build(receipt(),modified,commit_message='x',component_version='1.21.5.5.19.22'); raise AssertionError
except MergedLineageExecutionBoundCommitPreparationError as e: assert 'only_added_changes_allowed' in str(e)
bad=receipt(); bad['selected_source_rank']=0
try: g.build(bad,observed(),commit_message='x',component_version='1.21.5.5.19.22'); raise AssertionError
except MergedLineageExecutionBoundCommitPreparationError as e: assert 'file_write_execution_fingerprint_mismatch' in str(e)
changed=dict(p); changed['selected_source_rank']=0; assert 'commit_preparation_fingerprint_mismatch' in g.verify(changed).reasons
false=dict(p); false['staging_performed']=True; false.pop('commit_preparation_fingerprint'); false['commit_preparation_fingerprint']=hashlib.sha256(c(false)).hexdigest(); assert 'staging_performed_must_be_false' in g.verify(false).reasons
promoted=dict(p); promoted['promotion_performed']=True; promoted.pop('commit_preparation_fingerprint'); promoted['commit_preparation_fingerprint']=hashlib.sha256(c(promoted)).hexdigest(); assert 'promotion_performed_must_be_false' in g.verify(promoted).reasons
print(json.dumps({'exact_observed_change_set_allows_commit_preparation':'pass','merged_lineage_source_identity_preserved':'pass','preparation_is_deterministic':'pass','missing_change_rejected':'pass','extra_change_rejected':'pass','changed_hash_mismatch_rejected':'pass','non_added_change_rejected':'pass','source_rank_tamper_rejected':'pass','preparation_tamper_detected':'pass','false_staging_claim_rejected':'pass','false_promotion_claim_rejected':'pass'},indent=2))
