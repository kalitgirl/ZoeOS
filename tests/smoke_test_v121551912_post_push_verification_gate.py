import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.post_push_verification_gate import PostPushVerificationGate,PostPushVerificationGateError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
SHA="f74da14d1546324cf35fb4ca32608cfa792eb0d1"
BRANCH="agent/cognitive-v1-21-5-5-19-11-exact-sha-non-force-push-executor"
def push_receipt():
    r={"schema_version":1,"component_version":"1.21.5.5.19.11","record_kind":"exact_sha_non_force_push_execution_receipt","push_preparation_fingerprint":"a"*64,"validated_commit_sha":SHA,"remote_name":"origin","target_branch":BRANCH,"remote_head_before_push":"b"*40,"remote_head_after_push":SHA,"local_head_reverified":True,"local_branch_reverified":True,"remote_head_reverified_before_push":True,"non_force_ancestry_check_passed":True,"exact_validated_sha_pushed":True,"remote_head_verified_after_push":True,"push_performed":True,"force_push_performed":False,"merge_performed":False,"promotion_performed":False,"release_performed":False}
    r["push_execution_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r

def evidence(candidate=SHA,status="completed",conclusion="success"):
    return {"candidate_sha":candidate,"status":status,"conclusion":conclusion,"validation_run":32082927555,"validation_number":215}

g=PostPushVerificationGate()
d=g.build(push_receipt(),evidence(),observed_remote_sha=SHA,component_version="1.21.5.5.19.12")
assert g.verify(d).ok
assert d["merge_preparation_permitted_next"] is True
assert d["stable_promotion_permitted_next"] is False

d2=g.build(push_receipt(),evidence(),observed_remote_sha=SHA,component_version="1.21.5.5.19.12")
assert d2["post_push_verification_fingerprint"]==d["post_push_verification_fingerprint"]

for kwargs, expected in [
    ({"observed_remote_sha":"9"*40,"ev":evidence()},"observed_remote_sha_mismatch"),
    ({"observed_remote_sha":SHA,"ev":evidence(candidate="9"*40)},"validation_candidate_sha_mismatch"),
    ({"observed_remote_sha":SHA,"ev":evidence(status="in_progress",conclusion="")},"validation_status_must_be_completed"),
    ({"observed_remote_sha":SHA,"ev":evidence(conclusion="failure")},"validation_conclusion_must_be_success"),
]:
    try:
        g.build(push_receipt(),kwargs["ev"],observed_remote_sha=kwargs["observed_remote_sha"],component_version="1.21.5.5.19.12")
        raise AssertionError
    except PostPushVerificationGateError as exc:
        assert expected in str(exc)

bad=push_receipt(); bad["force_push_performed"]=True
try:
    g.build(bad,evidence(),observed_remote_sha=SHA,component_version="1.21.5.5.19.12"); raise AssertionError
except PostPushVerificationGateError as exc:
    assert "push_execution_fingerprint_mismatch" in str(exc)

changed=dict(d); changed["stable_promotion_permitted_next"]=True
assert "post_push_verification_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(d); false["stable_promotion_permitted_next"]=True; false.pop("post_push_verification_fingerprint"); false["post_push_verification_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "stable_promotion_must_remain_blocked" in g.verify(false).reasons
merged=dict(d); merged["merge_performed"]=True; merged.pop("post_push_verification_fingerprint"); merged["post_push_verification_fingerprint"]=hashlib.sha256(c(merged)).hexdigest()
assert "merge_performed_must_be_false" in g.verify(merged).reasons

print(json.dumps({"exact_remote_and_validation_sha_allow_merge_preparation":"pass","decision_is_deterministic":"pass","remote_sha_drift_rejected":"pass","wrong_validation_sha_rejected":"pass","pending_validation_rejected":"pass","failed_validation_rejected":"pass","tampered_push_receipt_rejected":"pass","decision_tamper_detected":"pass","stable_promotion_remains_blocked":"pass","false_merge_claim_rejected":"pass"},indent=2))
