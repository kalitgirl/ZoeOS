import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.expected_head_merge_executor import ExpectedHeadMergeExecutor, ExpectedHeadMergeExecutorError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
HEAD="7287d2ed2abebc29169ba54e97519215e7bbdbc2"
BASE="7cd1cbe904bcfd5d849469bf46e1cb20f5a49f06"
HEAD_BRANCH="agent/cognitive-v1-21-5-5-19-13-post-push-bound-merge-preparation"
BASE_BRANCH="agent/cognitive-v1-21-5-5-19-12-post-push-verification-gate"

def prep():
    p={"schema_version":1,"component_version":"1.21.5.5.19.13","record_kind":"post_push_bound_merge_preparation","post_push_verification_fingerprint":"a"*64,"pull_request_number":151,"pull_request_url":"https://github.com/kalitgirl/ZoeOS/pull/151","head_branch":HEAD_BRANCH,"head_sha":HEAD,"base_branch":BASE_BRANCH,"base_sha":BASE,"validation_run":32090901740,"validation_number":217,"exact_validated_head_verified":True,"exact_verified_base_verified":True,"pull_request_open_unmerged_mergeable":True,"pull_request_remains_draft":True,"merge_permitted_next":True,"merge_requires_expected_head_sha":True,"stable_promotion_permitted_next":False,"preparation_only":True,"merge_performed":False,"promotion_performed":False,"release_performed":False,"push_performed":False,"branch_deleted":False,"dedupe_key":"b"*64}
    p["merge_preparation_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p

def pr(): return {"number":151,"state":"open","merged":False,"mergeable":True,"draft":True,"base":BASE_BRANCH,"base_sha":BASE,"head":HEAD_BRANCH,"head_sha":HEAD}

calls=[]
def adapter(**kwargs): calls.append(kwargs); return {"merged":True,"sha":"c"*40,"message":"merged"}

e=ExpectedHeadMergeExecutor()
r=e.execute(prep(),pr(),adapter,repository_full_name="kalitgirl/ZoeOS",merge_method="merge",component_version="1.21.5.5.19.14")
assert e.verify_receipt(r).ok
assert calls[0]["expected_head_sha"]==HEAD
assert r["merge_commit_validation_required_next"] is True
assert r["stable_promotion_permitted_next"] is False
calls.clear(); r2=e.execute(prep(),pr(),adapter,repository_full_name="kalitgirl/ZoeOS",merge_method="merge",component_version="1.21.5.5.19.14")
assert r2["merge_execution_fingerprint"]==r["merge_execution_fingerprint"]

bad=pr(); bad["head_sha"]="9"*40; calls.clear()
try: e.execute(prep(),bad,adapter,repository_full_name="kalitgirl/ZoeOS",component_version="1.21.5.5.19.14"); raise AssertionError
except ExpectedHeadMergeExecutorError as exc: assert "fresh_pr_head_sha_mismatch" in str(exc)
assert calls==[]

bad=pr(); bad["base_sha"]="9"*40
try: e.execute(prep(),bad,adapter,repository_full_name="kalitgirl/ZoeOS",component_version="1.21.5.5.19.14"); raise AssertionError
except ExpectedHeadMergeExecutorError as exc: assert "fresh_pr_base_sha_mismatch" in str(exc)

bad=pr(); bad["draft"]=False
try: e.execute(prep(),bad,adapter,repository_full_name="kalitgirl/ZoeOS",component_version="1.21.5.5.19.14"); raise AssertionError
except ExpectedHeadMergeExecutorError as exc: assert "fresh_pr_must_remain_draft" in str(exc)

bad=pr(); bad["mergeable"]=False
try: e.execute(prep(),bad,adapter,repository_full_name="kalitgirl/ZoeOS",component_version="1.21.5.5.19.14"); raise AssertionError
except ExpectedHeadMergeExecutorError as exc: assert "fresh_pr_must_be_mergeable" in str(exc)

badp=prep(); badp["head_sha"]="9"*40
try: e.execute(badp,pr(),adapter,repository_full_name="kalitgirl/ZoeOS",component_version="1.21.5.5.19.14"); raise AssertionError
except ExpectedHeadMergeExecutorError as exc: assert "merge_preparation_fingerprint_mismatch" in str(exc)

def refuse(**kwargs): return {"merged":False,"sha":"","message":"head changed"}
try: e.execute(prep(),pr(),refuse,repository_full_name="kalitgirl/ZoeOS",component_version="1.21.5.5.19.14"); raise AssertionError
except ExpectedHeadMergeExecutorError as exc: assert "merge_adapter_did_not_confirm_merge" in str(exc)

changed=dict(r); changed["promotion_performed"]=True
assert "merge_execution_fingerprint_mismatch" in e.verify_receipt(changed).reasons
false=dict(r); false["promotion_performed"]=True; false.pop("merge_execution_fingerprint"); false["merge_execution_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "promotion_performed_must_be_false" in e.verify_receipt(false).reasons
deleted=dict(r); deleted["branch_deleted"]=True; deleted.pop("merge_execution_fingerprint"); deleted["merge_execution_fingerprint"]=hashlib.sha256(c(deleted)).hexdigest()
assert "branch_deleted_must_be_false" in e.verify_receipt(deleted).reasons

print(json.dumps({"fresh_exact_pr_identity_allows_expected_head_merge":"pass","expected_head_sha_is_passed_to_merge_adapter":"pass","receipt_is_deterministic":"pass","fresh_head_movement_rejected_before_merge":"pass","fresh_base_movement_rejected":"pass","non_draft_pr_rejected":"pass","unmergeable_pr_rejected":"pass","tampered_merge_preparation_rejected":"pass","merge_adapter_refusal_not_claimed_as_success":"pass","receipt_tamper_detected":"pass","stable_promotion_remains_blocked":"pass","branch_deletion_claim_rejected":"pass"},indent=2))
