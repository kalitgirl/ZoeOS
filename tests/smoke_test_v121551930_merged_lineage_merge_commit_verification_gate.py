import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.merged_lineage_merge_commit_verification_gate import *
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
MERGE="c"*40
def receipt(source="verified_merge_commit",rank=1):
 r={"schema_version":1,"component_version":"1.21.5.5.19.29","record_kind":"merged_lineage_expected_head_merge_execution_receipt","merge_preparation_fingerprint":"a"*64,"repository_full_name":"kalitgirl/ZoeOS","pull_request_number":167,"head_branch":"agent/example","expected_head_sha":"ca0348ceeddbc151103888ac5392ea07bc2535b6","base_branch":"agent/parent","base_sha":"674b38e7925651046c28aed58dd3a3db2f669b23","selected_parent_sha":"674b38e7925651046c28aed58dd3a3db2f669b23","selected_source_kind":source,"selected_source_rank":rank,"merged_lineage_choice_preserved":source=="verified_merge_commit","selection_source_identity_preserved_through_merge":True,"merge_method":"merge","merge_commit_sha":MERGE,"fresh_pr_identity_reverified":True,"expected_head_sha_enforced_at_merge":True,"merge_performed":True,"stable_promotion_permitted_next":False,"merge_commit_validation_required_next":True,"promotion_performed":False,"release_performed":False,"branch_deleted":False,"force_ref_update_performed":False}
 r["merge_execution_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
def ev(candidate=MERGE,status="completed",conclusion="success"): return {"candidate_sha":candidate,"status":status,"conclusion":conclusion,"validation_run":32175000000,"validation_number":234}
g=MergedLineageMergeCommitVerificationGate(); d=g.build(receipt(),ev(),component_version="1.21.5.5.19.30"); assert g.verify(d).ok and d["eligible_as_future_stable_parent"] is True and d["selected_source_rank"]==1
assert g.verify(g.build(receipt("verified_candidate",0),ev(),component_version="1.21.5.5.19.30")).ok
assert g.build(receipt(),ev(),component_version="1.21.5.5.19.30")["merge_commit_verification_fingerprint"]==d["merge_commit_verification_fingerprint"]
for e,n in [(ev(candidate="9"*40),"validation_candidate_sha_mismatch"),(ev(status="in_progress",conclusion=""),"validation_status_must_be_completed"),(ev(conclusion="failure"),"validation_conclusion_must_be_success")]:
 try: g.build(receipt(),e,component_version="1.21.5.5.19.30"); raise AssertionError
 except MergedLineageMergeCommitVerificationGateError as x: assert n in str(x)
bad=receipt(); bad["selected_source_rank"]=0
try: g.build(bad,ev(),component_version="1.21.5.5.19.30"); raise AssertionError
except MergedLineageMergeCommitVerificationGateError as x: assert "merge_execution_fingerprint_mismatch" in str(x)
changed=dict(d); changed["selected_source_rank"]=0; assert "merge_commit_verification_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(d); false["promotion_performed"]=True; false.pop("merge_commit_verification_fingerprint"); false["merge_commit_verification_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "promotion_performed_must_be_false" in g.verify(false).reasons
deleted=dict(d); deleted["branch_deleted"]=True; deleted.pop("merge_commit_verification_fingerprint"); deleted["merge_commit_verification_fingerprint"]=hashlib.sha256(c(deleted)).hexdigest(); assert "branch_deleted_must_be_false" in g.verify(deleted).reasons
print(json.dumps({"exact_merge_commit_success_validation_allows_future_stable_parent":"pass","merged_lineage_source_identity_preserved":"pass","ordinary_verified_candidate_identity_supported":"pass","decision_is_deterministic":"pass","wrong_validation_sha_rejected":"pass","pending_validation_rejected":"pass","failed_validation_rejected":"pass","lineage_rank_tamper_rejected":"pass","decision_tamper_detected":"pass","false_promotion_claim_rejected":"pass","false_branch_deletion_claim_rejected":"pass"},indent=2))
