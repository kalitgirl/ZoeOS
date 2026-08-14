import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.outcome_promotion_review import OutcomePromotionReviewRecorder,OutcomePromotionReviewError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
r={"ready_for_reviewed_promotion":True,"reasons":[],"request_fingerprint":"a"*64,"result_fingerprint":"b"*64,
   "outcome_preflight_provenance_fingerprint":"c"*64,"learned_recipe_fingerprint":"d"*64,
   "merge_authority":False,"promotion_authority":False}
b=OutcomePromotionReviewRecorder()
a=b.build(r,reviewer_id="trusted-reviewer",decision="approved",component_version="0.75.0")
assert b.verify(a).ok and a["outcome_preflight_provenance_fingerprint"]=="c"*64 and a["promotion_authority"] is False
j=b.build(r,reviewer_id="trusted-reviewer",decision="rejected",reason_codes=["manual_policy_block"],component_version="0.75.0")
assert b.verify(j).ok and j["reason_codes"]==["manual_policy_block"]
x=dict(r); x["ready_for_reviewed_promotion"]=False; x["reasons"]=["validation_not_passed"]
try:b.build(x,reviewer_id="r",decision="approved",component_version="0.75.0");raise AssertionError
except OutcomePromotionReviewError as e: assert "cannot_approve_blocked_readiness" in str(e)
try:b.build(r,reviewer_id="r",decision="rejected",component_version="0.75.0");raise AssertionError
except OutcomePromotionReviewError as e: assert "rejection_reason_required" in str(e)
for k in ("request_fingerprint","result_fingerprint","outcome_preflight_provenance_fingerprint","learned_recipe_fingerprint"):
    x=dict(r); x[k]=None
    try:b.build(x,reviewer_id="r",decision="approved",component_version="0.75.0");raise AssertionError
    except OutcomePromotionReviewError as e: assert "readiness_"+k+"_required" in str(e)
t=dict(a); t["learned_recipe_fingerprint"]="0"*64
assert "review_fingerprint_mismatch" in b.verify(t).reasons
auth=dict(a); auth["merge_authority"]=True; auth.pop("review_fingerprint"); auth["review_fingerprint"]=hashlib.sha256(c(auth)).hexdigest()
assert "merge_authority_must_be_false" in b.verify(auth).reasons
ev=b.learning_event(j)
assert ev["outcome"]=="rejected" and ev["failed_checks"]==["manual_policy_block"]
assert "reviewer_id" not in json.dumps(ev)
print(json.dumps({"approved_review_preserves_outcome_provenance":"pass","rejected_review_preserves_outcome_provenance":"pass",
"blocked_readiness_cannot_be_approved":"pass","rejection_reason_required":"pass","missing_lineage_rejected":"pass",
"review_tamper_detected":"pass","authority_escalation_rejected":"pass","privacy_minimised_learning_event":"pass"},indent=2))
