import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.merged_lineage_expected_head_merge_executor import MergedLineageExpectedHeadMergeExecutor,MergedLineageExpectedHeadMergeExecutorError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
HEAD="674b38e7925651046c28aed58dd3a3db2f669b23"; BASE="efcc40e343bdcb32640e731e1557f5b712cabd72"
HB="agent/cognitive-v1-21-5-5-19-28-merged-lineage-post-push-bound-merge-preparation"; BB="agent/cognitive-v1-21-5-5-19-27-merged-lineage-post-push-verification-gate"
def prep(source="verified_merge_commit",rank=1):
 p={"schema_version":1,"component_version":"1.21.5.5.19.28","record_kind":"merged_lineage_post_push_bound_merge_preparation","post_push_verification_fingerprint":"a"*64,"pull_request_number":166,"pull_request_url":"https://github.com/kalitgirl/ZoeOS/pull/166","head_branch":HB,"head_sha":HEAD,"base_branch":BB,"base_sha":BASE,"selected_parent_sha":BASE,"selected_source_kind":source,"selected_source_rank":rank,"merged_lineage_choice_preserved":source=="verified_merge_commit","selection_source_identity_preserved_through_merge_preparation":True,"validation_run":32164057560,"validation_number":232,"exact_validated_head_verified":True,"exact_verified_base_verified":True,"pull_request_open_unmerged_mergeable":True,"pull_request_remains_draft":True,"merge_permitted_next":True,"merge_requires_expected_head_sha":True,"stable_promotion_permitted_next":False,"preparation_only":True,"merge_performed":False,"promotion_performed":False,"release_performed":False,"push_performed":False,"branch_deleted":False}
 p["merge_preparation_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p
def pr(): return {"number":166,"state":"open","merged":False,"mergeable":True,"draft":True,"base":BB,"base_sha":BASE,"head":HB,"head_sha":HEAD}
calls=[]
def adapter(**kwargs): calls.append(kwargs); return {"merged":True,"sha":"c"*40}
e=MergedLineageExpectedHeadMergeExecutor(); r=e.execute(prep(),pr(),adapter,repository_full_name="kalitgirl/ZoeOS",component_version="1.21.5.5.19.29")
assert e.verify_receipt(r).ok and calls[0]["expected_head_sha"]==HEAD and r["selected_source_rank"]==1 and r["stable_promotion_permitted_next"] is False
assert e.verify_receipt(e.execute(prep("verified_candidate",0),pr(),adapter,repository_full_name="kalitgirl/ZoeOS",component_version="1.21.5.5.19.29")).ok
for key,val,needle in [("head_sha","9"*40,"fresh_pr_head_sha_mismatch"),("base_sha","9"*40,"fresh_pr_base_sha_mismatch"),("draft",False,"fresh_pr_must_remain_draft"),("mergeable",False,"fresh_pr_must_be_mergeable")]:
 bad=pr(); bad[key]=val; before=len(calls)
 try: e.execute(prep(),bad,adapter,repository_full_name="kalitgirl/ZoeOS",component_version="1.21.5.5.19.29"); raise AssertionError
 except MergedLineageExpectedHeadMergeExecutorError as x: assert needle in str(x)
 assert len(calls)==before
bad=prep(); bad["selected_source_rank"]=0
try: e.execute(bad,pr(),adapter,repository_full_name="kalitgirl/ZoeOS",component_version="1.21.5.5.19.29"); raise AssertionError
except MergedLineageExpectedHeadMergeExecutorError as x: assert "merge_preparation_fingerprint_mismatch" in str(x)
def refuse(**kwargs): return {"merged":False,"sha":""}
try: e.execute(prep(),pr(),refuse,repository_full_name="kalitgirl/ZoeOS",component_version="1.21.5.5.19.29"); raise AssertionError
except MergedLineageExpectedHeadMergeExecutorError as x: assert "merge_adapter_did_not_confirm_merge" in str(x)
changed=dict(r); changed["selected_source_rank"]=0
assert "merge_execution_fingerprint_mismatch" in e.verify_receipt(changed).reasons
false=dict(r); false["promotion_performed"]=True; false.pop("merge_execution_fingerprint"); false["merge_execution_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "promotion_performed_must_be_false" in e.verify_receipt(false).reasons
deleted=dict(r); deleted["branch_deleted"]=True; deleted.pop("merge_execution_fingerprint"); deleted["merge_execution_fingerprint"]=hashlib.sha256(c(deleted)).hexdigest()
assert "branch_deleted_must_be_false" in e.verify_receipt(deleted).reasons
print(json.dumps({"fresh_exact_pr_identity_allows_expected_head_merge":"pass","expected_head_sha_passed_to_merge_adapter":"pass","merged_lineage_source_identity_preserved_through_merge":"pass","ordinary_verified_candidate_identity_supported":"pass","fresh_head_drift_rejected_before_merge":"pass","fresh_base_drift_rejected_before_merge":"pass","non_draft_pr_rejected_before_merge":"pass","unmergeable_pr_rejected_before_merge":"pass","lineage_rank_tamper_rejected":"pass","merge_adapter_refusal_not_claimed_as_success":"pass","receipt_tamper_detected":"pass","false_promotion_claim_rejected":"pass","false_branch_deletion_claim_rejected":"pass"},indent=2))
