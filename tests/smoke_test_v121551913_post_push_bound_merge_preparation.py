import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.post_push_bound_merge_preparation import PostPushBoundMergePreparation,PostPushBoundMergePreparationError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
HEAD="7cd1cbe904bcfd5d849469bf46e1cb20f5a49f06"; BASE="f74da14d1546324cf35fb4ca32608cfa792eb0d1"; HB="agent/cognitive-v1-21-5-5-19-12-post-push-verification-gate"; BB="agent/cognitive-v1-21-5-5-19-11-exact-sha-non-force-push-executor"
def decision():
 d={"schema_version":1,"component_version":"1.21.5.5.19.12","decision_kind":"post_push_verification_gate","push_execution_fingerprint":"a"*64,"remote_name":"origin","target_branch":HB,"pushed_commit_sha":HEAD,"observed_remote_sha":HEAD,"validation_candidate_sha":HEAD,"validation_status":"completed","validation_conclusion":"success","validation_run":32087287230,"validation_number":216,"remote_still_matches_pushed_sha":True,"repository_validation_matches_pushed_sha":True,"repository_validation_completed_success":True,"merge_preparation_permitted_next":True,"stable_promotion_permitted_next":False,"decision_advisory_only":True,"merge_performed":False,"promotion_performed":False,"release_performed":False,"push_performed":False}
 d["post_push_verification_fingerprint"]=hashlib.sha256(c(d)).hexdigest(); return d
def pr(): return {"url":"https://github.com/kalitgirl/ZoeOS/pull/150","number":150,"state":"open","merged":False,"mergeable":True,"draft":True,"base":BB,"base_sha":BASE,"head":HB,"head_sha":HEAD}
g=PostPushBoundMergePreparation(); p=g.build(decision(),pr(),intended_base_branch=BB,intended_base_sha=BASE,component_version="1.21.5.5.19.13")
assert g.verify(p).ok and p["merge_permitted_next"] is True and p["stable_promotion_permitted_next"] is False
p2=g.build(decision(),pr(),intended_base_branch=BB,intended_base_sha=BASE,component_version="1.21.5.5.19.13"); assert p2["merge_preparation_fingerprint"]==p["merge_preparation_fingerprint"]
for field,value,needle in [("head_sha","9"*40,"pull_request_head_sha_mismatch"),("base_sha","9"*40,"pull_request_base_sha_mismatch"),("base","main","pull_request_base_branch_mismatch"),("draft",False,"pull_request_must_remain_draft"),("mergeable",False,"pull_request_must_be_mergeable")]:
 bad=pr(); bad[field]=value
 try: g.build(decision(),bad,intended_base_branch=BB,intended_base_sha=BASE,component_version="1.21.5.5.19.13"); raise AssertionError
 except PostPushBoundMergePreparationError as e: assert needle in str(e)
bd=decision(); bd["validation_conclusion"]="failure"
try: g.build(bd,pr(),intended_base_branch=BB,intended_base_sha=BASE,component_version="1.21.5.5.19.13"); raise AssertionError
except PostPushBoundMergePreparationError as e: assert "post_push_verification_fingerprint_mismatch" in str(e)
changed=dict(p); changed["merge_performed"]=True; assert "merge_preparation_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(p); false["stable_promotion_permitted_next"]=True; false.pop("merge_preparation_fingerprint"); false["merge_preparation_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "stable_promotion_must_remain_blocked" in g.verify(false).reasons
merged=dict(p); merged["merge_performed"]=True; merged.pop("merge_preparation_fingerprint"); merged["merge_preparation_fingerprint"]=hashlib.sha256(c(merged)).hexdigest(); assert "merge_performed_must_be_false" in g.verify(merged).reasons
print(json.dumps({"exact_pr_head_and_base_allow_merge_preparation":"pass","preparation_is_deterministic":"pass","pr_head_sha_drift_rejected":"pass","pr_base_sha_drift_rejected":"pass","pr_base_branch_drift_rejected":"pass","non_draft_pr_rejected":"pass","unmergeable_pr_rejected":"pass","tampered_post_push_decision_rejected":"pass","preparation_tamper_detected":"pass","stable_promotion_remains_blocked":"pass","false_merge_claim_rejected":"pass"},indent=2))
