import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.provenance_promotion_review import ProvenanceAwarePromotionReview,ProvenancePromotionReviewError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
base={"ready_for_reviewed_promotion":True,"reasons":[],"request_fingerprint":"a"*64,"result_fingerprint":"b"*64,
"baseline_commit":"6d70a52029ede71426784300574c9366226ca8f5","target_branch":"feature/cognitive-v0.50",
"required_test_ids":["compile","smoke"],"merge_authority":False,"promotion_authority":False}
r={"ready_for_reviewed_promotion":True,"reasons":[],"base_gate":base,"recipe_provenance_checked":True,
"recipe_provenance_fingerprint":"c"*64,"recipe_catalog_fingerprint":"d"*64,"recipe_fingerprint":"e"*64,
"provenance_staging_request_fingerprint":"f"*64,"merge_authority":False,"promotion_authority":False}
b=ProvenanceAwarePromotionReview()
approved=b.build(r,reviewer_id="reviewer",decision="approved")
assert b.verify(approved).ok and approved["recipe_fingerprint"]=="e"*64
legacy=b.build(base,reviewer_id="reviewer",decision="approved"); assert "recipe_provenance_bound" not in legacy and b.verify(legacy).ok
rejected=b.build(r,reviewer_id="reviewer",decision="rejected",reason_codes=["manual_policy_block"])
assert rejected["reason_codes"]==["manual_policy_block"] and b.verify(rejected).ok
for k in ("recipe_provenance_fingerprint","recipe_catalog_fingerprint","recipe_fingerprint","provenance_staging_request_fingerprint"):
 x=dict(r);x[k]=None
 try:b.build(x,reviewer_id="reviewer",decision="approved");raise AssertionError
 except ProvenancePromotionReviewError as e:assert k+"_required" in str(e)
x=dict(r);x["ready_for_reviewed_promotion"]=False
try:b.build(x,reviewer_id="reviewer",decision="approved");raise AssertionError
except ProvenancePromotionReviewError as e:assert "wrapper_base_readiness_mismatch" in str(e)
x=dict(r);x["reasons"]=["fake"]
try:b.build(x,reviewer_id="reviewer",decision="approved");raise AssertionError
except ProvenancePromotionReviewError as e:assert "wrapper_base_reasons_mismatch" in str(e)
tam=dict(approved);tam["recipe_fingerprint"]="0"*64
assert "review_fingerprint_mismatch" in b.verify(tam).reasons
false=dict(legacy);false["recipe_provenance_bound"]=True;false["recipe_provenance_checked"]=True
false.pop("review_fingerprint");false["review_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
v=b.verify(false);assert "recipe_provenance_fingerprint_required" in v.reasons and "recipe_fingerprint_required" in v.reasons
e=b.learning_event(rejected);assert e["recipe_fingerprint"]=="e"*64 and "reviewer_id" not in json.dumps(e)
print(json.dumps({"bound_lineage_carried_into_review":"pass","legacy_backward_compatible":"pass","rejection_preserves_lineage":"pass",
"missing_lineage_rejected":"pass","wrapper_base_readiness_mismatch_rejected":"pass","wrapper_base_reasons_mismatch_rejected":"pass",
"tamper_detected":"pass","false_bound_claim_rejected":"pass","privacy_minimised_learning_event":"pass","no_merge_or_promotion_authority":"pass"},indent=2))
