import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.promotion_result_learning_bridge import (
    PromotionResultLearningBridge,
    PromotionResultLearningBridgeError,
)
from zoeos_integration.promotion_outcome_learning_ledger import (
    PromotionOutcomeLearningLedger,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

checks=["baseline_still_matches","all_required_tests_remain_passed"]

def make_result(*,passed=True,release=True,artifact=True,ref_match=True):
    expected="f"*40
    observed=expected if ref_match else "0"*40
    status="passed" if passed else "failed"
    result={
        "schema_version":1,
        "component_version":"0.77.0",
        "packet_fingerprint":"a"*64,
        "review_fingerprint":"b"*64,
        "request_fingerprint":"c"*64,
        "result_fingerprint":"d"*64,
        "outcome_preflight_provenance_fingerprint":"e"*64,
        "learned_recipe_fingerprint":"1"*64,
        "promoter_id":"trusted-promoter",
        "expected_head_commit":expected,
        "observed_ref_after":observed,
        "required_promoter_checks":checks,
        "check_results":[
            {"check_id":"baseline_still_matches","status":status},
            {"check_id":"all_required_tests_remain_passed","status":"passed"},
        ],
        "artifact_observed":artifact,
        "release_observed":release,
        "promotion_status":"succeeded",
        "claims_promoted":True,
        "merge_authority":False,
        "promotion_authority":False,
    }
    success=passed and release and artifact and ref_match
    result["promotion_status"]="succeeded" if success else "failed"
    result["claims_promoted"]=success
    result["outcome_fingerprint"]=hashlib.sha256(c(result)).hexdigest()
    return result

success=make_result()
event=PromotionResultLearningBridge.event_from_result(success)
assert event=={
    "event_type":"learned_promotion_outcome",
    "outcome":"succeeded",
    "failed_checks":[],
    "packet_fingerprint":"a"*64,
    "learned_recipe_fingerprint":"1"*64,
    "outcome_fingerprint":success["outcome_fingerprint"],
    "advisory_only":True,
}

failed=make_result(passed=False,release=False,artifact=False,ref_match=False)
event=PromotionResultLearningBridge.event_from_result(failed)
assert event["outcome"]=="failed"
assert event["failed_checks"]==[
    "baseline_still_matches",
    "promotion_artifact_not_observed",
    "promotion_ref_mismatch",
    "promotion_release_not_observed",
]

raw=json.dumps(event)
for forbidden in ("promoter_id","expected_head_commit","observed_ref_after"):
    assert forbidden not in raw

path=Path(tempfile.mkdtemp())/"PROMOTION_OUTCOME_LEARNING.jsonl"
ledger=PromotionOutcomeLearningLedger(path)
appended=PromotionResultLearningBridge.append_verified_result(failed,ledger)
assert appended["ledger_record"]["outcome"]=="failed"
assert appended["execution_authority"] is False
assert appended["promotion_authority"] is False

tampered=dict(failed)
tampered["learned_recipe_fingerprint"]="2"*64
try:
    PromotionResultLearningBridge.event_from_result(tampered)
    raise AssertionError("tampered result accepted")
except PromotionResultLearningBridgeError as exc:
    assert "outcome_fingerprint_mismatch" in str(exc)

try:
    PromotionResultLearningBridge.append_verified_result(failed,object())
    raise AssertionError("arbitrary ledger accepted")
except TypeError as exc:
    assert str(exc)=="promotion_outcome_learning_ledger_required"

print(json.dumps({
    "successful_result_maps_to_success_learning":"pass",
    "failure_facts_map_to_blocker_classes":"pass",
    "privacy_minimised_event":"pass",
    "verified_result_appends_to_existing_ledger":"pass",
    "tampered_result_rejected":"pass",
    "arbitrary_ledger_rejected":"pass",
    "no_execution_push_merge_or_promotion_authority":"pass"
},indent=2))
