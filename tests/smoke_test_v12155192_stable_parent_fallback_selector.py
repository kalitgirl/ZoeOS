import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.stable_parent_fallback_selector import (
    StableParentFallbackSelector,
    StableParentFallbackSelectorError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

VERIFIED="de73df1f69808f0644307f27e5b0e23e6c8ee38f"
PENDING="5ae3bae3b056c63515cdace5dc7b640e8e2b6eb4"
OLDER="277ac8cdc70053fbb6a00f3d626fb98aa3cb0c17"
FAILED="827b846b6f35d2ddaa60501577efe04d9400c113"

def guard(sha,status,conclusion="",number=0,run=0):
    eligible=status=="completed" and conclusion=="success"
    classification=(
        "verified_stable" if eligible
        else "unverified_pending"
        if status in {"missing","pending","queued","in_progress"}
        else "verified_non_success"
    )
    d={
        "schema_version":1,
        "component_version":"1.21.5.5.19.1",
        "decision_kind":"repository_verification_state_guard",
        "candidate_sha":sha,
        "status":status,
        "conclusion":conclusion,
        "validation_run":run,
        "validation_number":number,
        "reported_status_count":1 if status=="completed" else 0,
        "classification":classification,
        "eligible_as_stable_parent":eligible,
        "next_safe_action":(
            "eligible_as_stable_parent" if eligible
            else "hold_and_recheck_exact_sha"
            if classification=="unverified_pending"
            else "quarantine_or_repair_candidate"
        ),
        "missing_or_pending_is_not_success":True,
        "completed_non_success_is_not_success":True,
        "exact_sha_success_required":True,
        "decision_advisory_only":True,
        "repository_action_performed":False,
        "promotion_performed":False,
    }
    d["repository_verification_guard_fingerprint"]=hashlib.sha256(c(d)).hexdigest()
    return d

selector=StableParentFallbackSelector(max_candidates=8)

result=selector.select([
    guard(OLDER,"completed","success",201,32023795272),
    guard(VERIFIED,"completed","success",202,32027000000),
    guard(PENDING,"pending"),
    guard(FAILED,"completed","failure",203,32030000000),
],component_version="1.21.5.5.19.2")

assert selector.verify(result).ok
assert result["selected_parent_sha"]==VERIFIED
assert result["pending_candidates_are_skipped"] is True
assert result["completed_non_success_candidates_are_skipped"] is True
assert {x["candidate_sha"] for x in result["skipped_candidates"]}=={OLDER,PENDING,FAILED}

pending_new=selector.select([
    guard(VERIFIED,"completed","success",202,32027000000),
    guard(PENDING,"pending"),
],component_version="1.21.5.5.19.2")
assert pending_new["selected_parent_sha"]==VERIFIED

failed_new=selector.select([
    guard(VERIFIED,"completed","success",202,32027000000),
    guard(FAILED,"completed","failure",203,32030000000),
],component_version="1.21.5.5.19.2")
assert failed_new["selected_parent_sha"]==VERIFIED

future="9"*40
future_ok=selector.select([
    guard(VERIFIED,"completed","success",202,32027000000),
    guard(future,"completed","success",204,32040000000),
],component_version="1.21.5.5.19.2")
assert future_ok["selected_parent_sha"]==future

result2=selector.select([
    guard(OLDER,"completed","success",201,32023795272),
    guard(VERIFIED,"completed","success",202,32027000000),
    guard(PENDING,"pending"),
    guard(FAILED,"completed","failure",203,32030000000),
],component_version="1.21.5.5.19.2")
assert result2["stable_parent_selection_fingerprint"]==result["stable_parent_selection_fingerprint"]

try:
    selector.select([
        guard(PENDING,"pending"),
        guard(FAILED,"completed","failure",203,32030000000),
    ],component_version="1.21.5.5.19.2")
    raise AssertionError("no-stable set accepted")
except StableParentFallbackSelectorError as exc:
    assert "no_verified_stable_parent_available" in str(exc)

bad=guard(VERIFIED,"completed","success",202,32027000000)
bad["eligible_as_stable_parent"]=False
try:
    selector.select([bad],component_version="1.21.5.5.19.2")
    raise AssertionError("tampered guard accepted")
except StableParentFallbackSelectorError as exc:
    assert "guard_fingerprint_mismatch" in str(exc)

try:
    selector.select([
        guard(VERIFIED,"completed","success",202,32027000000),
        guard(VERIFIED,"completed","success",202,32027000000),
    ],component_version="1.21.5.5.19.2")
    raise AssertionError("duplicate candidate accepted")
except StableParentFallbackSelectorError as exc:
    assert "duplicate_candidate_sha" in str(exc)

changed=dict(result)
changed["selected_parent_sha"]=PENDING
assert "stable_parent_selection_fingerprint_mismatch" in selector.verify(changed).reasons

false=dict(result)
false["promotion_performed"]=True
false.pop("stable_parent_selection_fingerprint")
false["stable_parent_selection_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "promotion_performed_must_be_false" in selector.verify(false).reasons

print(json.dumps({
    "newest_verified_success_selected":"pass",
    "newer_pending_candidate_is_skipped":"pass",
    "newer_failed_candidate_is_skipped":"pass",
    "later_successful_candidate_can_advance":"pass",
    "selection_is_deterministic":"pass",
    "no_stable_parent_fails_closed":"pass",
    "tampered_guard_rejected":"pass",
    "duplicate_candidate_rejected":"pass",
    "selection_tamper_detected":"pass",
    "false_promotion_claim_rejected":"pass"
},indent=2))
