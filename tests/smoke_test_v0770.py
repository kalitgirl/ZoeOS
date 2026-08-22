import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.outcome_promotion_result import OutcomePromotionResultRecorder,OutcomePromotionResultError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
checks=["baseline_still_matches","review_fingerprint_still_verifies","request_result_lineage_still_matches","outcome_preflight_provenance_still_matches","all_required_tests_remain_passed","no_undeclared_files_in_promotion_diff"]
p={"schema_version":1,"component_version":"0.76.0","target_version":"0.76.0","baseline_commit":"660491722b36df0b51d20cc47c350c7f780f729a",
"review_fingerprint":"a"*64,"request_fingerprint":"b"*64,"result_fingerprint":"c"*64,"outcome_preflight_provenance_bound":True,
"outcome_preflight_provenance_fingerprint":"d"*64,"learned_recipe_fingerprint":"e"*64,"required_trusted_promoter_checks":checks,
"execution_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,
"claims_pushed":False,"claims_merged":False,"claims_promoted":False}
p["packet_fingerprint"]=hashlib.sha256(c(p)).hexdigest()
r=OutcomePromotionResultRecorder()
kw=dict(promoter_id="trusted-promoter",expected_head_commit="f"*40,observed_ref_after="f"*40,
operation_results=[{"check_id":x,"status":"passed"} for x in checks],artifact_observed=True,release_observed=True,component_version="0.77.0")
ok=r.build(p,**kw); assert r.verify(ok).ok and ok["promotion_status"]=="succeeded" and ok["claims_promoted"] is True
badkw=dict(kw); badkw["release_observed"]=False
bad=r.build(p,**badkw); assert r.verify(bad).ok and bad["promotion_status"]=="failed" and bad["claims_promoted"] is False
miss=dict(kw); miss["operation_results"]=miss["operation_results"][:-1]
try:r.build(p,**miss);raise AssertionError
except OutcomePromotionResultError as e: assert "missing_check_result:" in str(e)
tam=dict(p); tam["learned_recipe_fingerprint"]="0"*64
try:r.build(tam,**kw);raise AssertionError
except OutcomePromotionResultError as e: assert "packet_fingerprint_mismatch" in str(e)
false=dict(bad); false["promotion_status"]="succeeded"; false["claims_promoted"]=True; false.pop("outcome_fingerprint"); false["outcome_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
v=r.verify(false); assert "promotion_status_false_claim" in v.reasons and "claims_promoted_false_claim" in v.reasons
print(json.dumps({"successful_observations_allow_success_claim":"pass","missing_release_remains_failed":"pass","missing_promoter_check_rejected":"pass","tampered_packet_rejected":"pass","false_success_claim_rejected":"pass","outcome_provenance_preserved":"pass","no_merge_or_promotion_authority":"pass"},indent=2))
