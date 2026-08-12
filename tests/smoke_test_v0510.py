import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.provenance_promotion_packet import ProvenanceAwarePromotionPacket,ProvenancePromotionPacketError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
baseline="9eab6aacb5a6f107789157ce85e8879dfa0e929e"
review={
 "schema_version":1,"component_version":"0.50.0","reviewer_id":"trusted-reviewer","review_decision":"approved","reason_codes":[],
 "ready_for_reviewed_promotion":True,"readiness_reasons":[],"request_fingerprint":"a"*64,"result_fingerprint":"b"*64,
 "baseline_commit":baseline,"target_branch":"feature/cognitive-v0.51","required_test_ids":["compile","smoke"],
 "claims_pushed":False,"claims_merged":False,"claims_promoted":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,
 "recipe_provenance_bound":True,"recipe_provenance_checked":True,"recipe_provenance_fingerprint":"c"*64,
 "recipe_catalog_fingerprint":"d"*64,"recipe_fingerprint":"e"*64,"provenance_staging_request_fingerprint":"f"*64,
}
review["review_fingerprint"]=hashlib.sha256(c(review)).hexdigest()
builder=ProvenanceAwarePromotionPacket()
packet=builder.build(review,current_baseline_commit=baseline,target_version="0.51.0")
assert builder.verify(packet).ok
assert packet["recipe_provenance_bound"] is True
assert packet["provenance_review_fingerprint"]==review["review_fingerprint"]
assert packet["execution_authority"] is False and packet["promotion_authority"] is False

legacy={k:v for k,v in review.items() if not k.startswith("recipe_") and k!="provenance_staging_request_fingerprint"}
legacy.pop("review_fingerprint"); legacy["review_fingerprint"]=hashlib.sha256(c(legacy)).hexdigest()
legacy_packet=builder.build(legacy,current_baseline_commit=baseline,target_version="0.51.0")
assert "recipe_provenance_bound" not in legacy_packet and builder.verify(legacy_packet).ok

missing=dict(review); missing["recipe_provenance_checked"]=False
missing.pop("review_fingerprint"); missing["review_fingerprint"]=hashlib.sha256(c(missing)).hexdigest()
try: builder.build(missing,current_baseline_commit=baseline,target_version="0.51.0"); raise AssertionError
except ProvenancePromotionPacketError as e: assert "recipe_provenance_checked_required" in str(e)

for key in ("recipe_provenance_fingerprint","recipe_catalog_fingerprint","recipe_fingerprint","provenance_staging_request_fingerprint"):
    bad=dict(review); bad[key]=None; bad.pop("review_fingerprint"); bad["review_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
    try: builder.build(bad,current_baseline_commit=baseline,target_version="0.51.0"); raise AssertionError
    except ProvenancePromotionPacketError as e: assert key+"_required" in str(e)

try: builder.build(review,current_baseline_commit="0"*40,target_version="0.51.0"); raise AssertionError
except Exception as e: assert "baseline_commit_mismatch" in str(e)

tampered=dict(packet); tampered["recipe_fingerprint"]="0"*64
assert "packet_fingerprint_mismatch" in builder.verify(tampered).reasons

false_bound=dict(legacy_packet); false_bound["recipe_provenance_bound"]=True; false_bound["recipe_provenance_checked"]=True
false_bound.pop("packet_fingerprint"); false_bound["packet_fingerprint"]=hashlib.sha256(c(false_bound)).hexdigest()
v=builder.verify(false_bound)
assert "recipe_provenance_fingerprint_required" in v.reasons
assert "provenance_review_fingerprint_required" in v.reasons

wrong_review=dict(packet); wrong_review["provenance_review_fingerprint"]="1"*64
wrong_review.pop("packet_fingerprint"); wrong_review["packet_fingerprint"]=hashlib.sha256(c(wrong_review)).hexdigest()
assert "provenance_review_fingerprint_mismatch" in builder.verify(wrong_review).reasons

event=builder.learning_event_from_error("recipe_fingerprint_required|baseline_commit_mismatch")
assert event["failed_checks"]==["baseline_commit_mismatch","recipe_fingerprint_required"]
assert event["advisory_only"] is True

print(json.dumps({
 "bound_review_lineage_carried_into_packet":"pass",
 "legacy_packet_backward_compatible":"pass",
 "missing_checked_flag_rejected":"pass",
 "missing_lineage_rejected":"pass",
 "base_baseline_check_preserved":"pass",
 "extended_packet_tamper_detected":"pass",
 "false_bound_claim_rejected":"pass",
 "review_fingerprint_lineage_enforced":"pass",
 "privacy_minimised_blocker_learning":"pass",
 "no_execution_or_promotion_authority":"pass"
},indent=2))
