import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.merged_lineage_post_push_verification_gate import (
    MergedLineagePostPushVerificationGate,MergedLineagePostPushVerificationGateError
)
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
SHA="48399d34b74f9dc7a7e6bcfd498cc454b6d87839"
BRANCH="agent/cognitive-v1-21-5-5-19-26-merged-lineage-exact-sha-non-force-push-executor"
def receipt(source="verified_merge_commit",rank=1):
 r={"schema_version":1,"component_version":"1.21.5.5.19.26",
 "record_kind":"merged_lineage_exact_sha_non_force_push_execution_receipt",
 "push_preparation_fingerprint":"a"*64,"validated_commit_sha":SHA,"remote_name":"origin","target_branch":BRANCH,
 "selected_parent_sha":"3e1b32058914163c2f00f6821c3b7a1b99f54144",
 "selected_source_kind":source,"selected_source_rank":rank,"merged_lineage_choice_preserved":source=="verified_merge_commit",
 "selection_source_identity_preserved_through_push":True,"remote_head_before_push":"b"*40,"remote_head_after_push":SHA,
 "local_head_reverified":True,"local_branch_reverified":True,"remote_head_reverified_before_push":True,
 "non_force_ancestry_check_passed":True,"exact_validated_sha_pushed":True,"remote_head_verified_after_push":True,
 "push_performed":True,"force_push_performed":False,"merge_performed":False,"promotion_performed":False,
 "release_performed":False,"branch_deleted":False}
 r["push_execution_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
def evidence(candidate=SHA,status="completed",conclusion="success"):
 return {"candidate_sha":candidate,"status":status,"conclusion":conclusion,"validation_run":32152780963,"validation_number":230}
g=MergedLineagePostPushVerificationGate()
d=g.build(receipt(),evidence(),observed_remote_sha=SHA,component_version="1.21.5.5.19.27")
assert g.verify(d).ok and d["selected_source_rank"]==1 and d["merge_preparation_permitted_next"] is True
assert d["stable_promotion_permitted_next"] is False
assert g.build(receipt(),evidence(),observed_remote_sha=SHA,component_version="1.21.5.5.19.27")["post_push_verification_fingerprint"]==d["post_push_verification_fingerprint"]
assert g.verify(g.build(receipt("verified_candidate",0),evidence(),observed_remote_sha=SHA,component_version="1.21.5.5.19.27")).ok
for obs,ev,needle in [
 ("9"*40,evidence(),"observed_remote_sha_mismatch"),
 (SHA,evidence(candidate="9"*40),"validation_candidate_sha_mismatch"),
 (SHA,evidence(status="in_progress",conclusion=""),"validation_status_must_be_completed"),
 (SHA,evidence(conclusion="failure"),"validation_conclusion_must_be_success"),
]:
 try: g.build(receipt(),ev,observed_remote_sha=obs,component_version="1.21.5.5.19.27"); raise AssertionError
 except MergedLineagePostPushVerificationGateError as e: assert needle in str(e)
bad=receipt(); bad["selected_source_rank"]=0
try: g.build(bad,evidence(),observed_remote_sha=SHA,component_version="1.21.5.5.19.27"); raise AssertionError
except MergedLineagePostPushVerificationGateError as e: assert "push_execution_fingerprint_mismatch" in str(e)
changed=dict(d); changed["selected_source_rank"]=0
assert "post_push_verification_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(d); false["stable_promotion_permitted_next"]=True; false.pop("post_push_verification_fingerprint"); false["post_push_verification_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "stable_promotion_must_remain_blocked" in g.verify(false).reasons
merged=dict(d); merged["merge_performed"]=True; merged.pop("post_push_verification_fingerprint"); merged["post_push_verification_fingerprint"]=hashlib.sha256(c(merged)).hexdigest()
assert "merge_performed_must_be_false" in g.verify(merged).reasons
print(json.dumps({
 "exact_remote_and_validation_sha_allow_merge_preparation":"pass",
 "merged_lineage_source_identity_preserved":"pass",
 "ordinary_verified_candidate_identity_supported":"pass",
 "decision_is_deterministic":"pass",
 "remote_sha_drift_rejected":"pass","wrong_validation_sha_rejected":"pass",
 "pending_validation_rejected":"pass","failed_validation_rejected":"pass",
 "lineage_rank_tamper_rejected":"pass","decision_tamper_detected":"pass",
 "stable_promotion_remains_blocked":"pass","false_merge_claim_rejected":"pass"
},indent=2))
