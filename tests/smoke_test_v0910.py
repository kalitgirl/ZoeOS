import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.distinct_recurrence_promotion_result import (
    DistinctRecurrencePromotionResultRecorder,
    DistinctRecurrencePromotionResultError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

checks=[
    "baseline_still_matches",
    "review_fingerprint_still_verifies",
    "request_validation_lineage_still_matches",
    "distinct_recurrence_provenance_still_matches",
    "minimum_distinct_recurrence_still_holds",
    "all_required_tests_remain_passed",
    "no_undeclared_files_in_promotion_diff",
]
packet={
    "schema_version":1,
    "component_version":"0.90.0",
    "target_version":"0.90.0",
    "baseline_commit":"2183491a17331423afe82e3dcf29b34bae0acfb1",
    "review_fingerprint":"a"*64,
    "request_fingerprint":"b"*64,
    "validation_result_fingerprint":"c"*64,
    "distinct_recurrence_provenance_bound":True,
    "distinct_recurrence_provenance_fingerprint":"d"*64,
    "learned_recipe_fingerprint":"e"*64,
    "distinct_outcome_count":2,
    "required_trusted_promoter_checks":checks,
    "execution_authority":False,"push_authority":False,
    "merge_authority":False,"promotion_authority":False,
    "claims_pushed":False,"claims_merged":False,"claims_promoted":False,
}
packet["packet_fingerprint"]=hashlib.sha256(c(packet)).hexdigest()

rec=DistinctRecurrencePromotionResultRecorder()
kwargs=dict(
    promoter_id="trusted-promoter",
    expected_head_commit="f"*40,
    observed_ref_after="f"*40,
    check_results=[{"check_id":x,"status":"passed"} for x in checks],
    artifact_observed=True,
    release_observed=True,
    component_version="0.91.0",
)

ok=rec.build(packet,**kwargs)
assert rec.verify(ok).ok
assert ok["promotion_status"]=="succeeded"
assert ok["claims_promoted"] is True
assert ok["distinct_outcome_count"]==2
assert ok["distinct_recurrence_provenance_fingerprint"]=="d"*64

failed=dict(kwargs)
failed["release_observed"]=False
bad=rec.build(packet,**failed)
assert rec.verify(bad).ok
assert bad["promotion_status"]=="failed"
assert bad["claims_promoted"] is False

missing=dict(kwargs)
missing["check_results"]=missing["check_results"][:-1]
try:
    rec.build(packet,**missing)
    raise AssertionError("missing promoter check accepted")
except DistinctRecurrencePromotionResultError as exc:
    assert "missing_check_result:" in str(exc)

tampered=dict(packet)
tampered["distinct_outcome_count"]=1
try:
    rec.build(tampered,**kwargs)
    raise AssertionError("tampered packet accepted")
except DistinctRecurrencePromotionResultError as exc:
    assert "packet_fingerprint_mismatch" in str(exc)

false=dict(bad)
false["promotion_status"]="succeeded"
false["claims_promoted"]=True
false.pop("outcome_fingerprint")
false["outcome_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
v=rec.verify(false)
assert "promotion_status_false_claim" in v.reasons
assert "claims_promoted_false_claim" in v.reasons

event=rec.learning_event(bad)
assert event["outcome"]=="failed"
assert event["failed_checks"]==["promotion_release_not_observed"]
raw=json.dumps(event)
assert "promoter_id" not in raw
assert "observed_ref_after" not in raw

authority=dict(ok)
authority["merge_authority"]=True
authority.pop("outcome_fingerprint")
authority["outcome_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "merge_authority_must_be_false" in rec.verify(authority).reasons

print(json.dumps({
    "successful_observations_allow_success_claim":"pass",
    "missing_release_remains_failed":"pass",
    "missing_promoter_check_rejected":"pass",
    "tampered_packet_rejected":"pass",
    "false_success_claim_rejected":"pass",
    "distinct_recurrence_lineage_preserved":"pass",
    "privacy_minimised_learning_event":"pass",
    "authority_escalation_rejected":"pass",
    "no_merge_or_promotion_authority":"pass"
},indent=2))
