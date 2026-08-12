import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.provenance_promotion_outcome import ProvenanceAwarePromotionOutcome,ProvenancePromotionOutcomeError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
baseline="e63ca319d7d6cee3f5839fd232e9c347762058a9"
checks=["baseline_still_matches","review_fingerprint_still_verifies","validation_result_still_matches_review","all_required_tests_remain_passed","no_undeclared_files_in_promotion_diff"]
packet={"schema_version":1,"component_version":"0.51.0","target_version":"0.52.0","baseline_commit":baseline,"target_branch":"feature/cognitive-v0.52","request_fingerprint":"a"*64,"result_fingerprint":"b"*64,"review_fingerprint":"c"*64,"reviewer_id":"trusted-reviewer","required_test_ids":["compile","smoke"],"approved_for_trusted_promotion_review":True,"required_trusted_promoter_checks":checks,"execution_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False,"recipe_provenance_bound":True,"recipe_provenance_checked":True,"recipe_provenance_fingerprint":"d"*64,"recipe_catalog_fingerprint":"e"*64,"recipe_fingerprint":"f"*64,"provenance_staging_request_fingerprint":"1"*64,"provenance_review_fingerprint":"c"*64}
packet["packet_fingerprint"]=hashlib.sha256(c(packet)).hexdigest()
kwargs={"promoter_id":"trusted-promoter-v1","observed_baseline_before":baseline,"expected_head_commit":"2"*40,"observed_ref_after":"2"*40,"operation_results":[{"check_id":x,"status":"passed"} for x in checks],"artifact_name":"ZoeOS_Cognitive_Core_v0.52.0.zip","artifact_sha256":"3"*64,"artifact_observed":True,"release_observed":True}
b=ProvenanceAwarePromotionOutcome(); success=b.build(packet,**kwargs); assert success["promotion_status"]=="succeeded" and success["provenance_packet_fingerprint"]==packet["packet_fingerprint"] and b.verify(success).ok
legacy={k:v for k,v in packet.items() if not k.startswith("recipe_") and not k.startswith("provenance_")}; legacy.pop("packet_fingerprint"); legacy["packet_fingerprint"]=hashlib.sha256(c(legacy)).hexdigest(); legacy_out=b.build(legacy,**kwargs); assert "recipe_provenance_bound" not in legacy_out and b.verify(legacy_out).ok
partial=dict(kwargs); partial["release_observed"]=False; failed=b.build(packet,**partial); assert failed["promotion_status"]=="failed" and failed["recipe_fingerprint"]=="f"*64 and b.verify(failed).ok
bad=dict(packet); bad["recipe_provenance_checked"]=False; bad.pop("packet_fingerprint"); bad["packet_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:b.build(bad,**kwargs);raise AssertionError
except ProvenancePromotionOutcomeError as e: assert "recipe_provenance_checked_required" in str(e)
for key in ("recipe_provenance_fingerprint","recipe_catalog_fingerprint","recipe_fingerprint","provenance_staging_request_fingerprint","provenance_review_fingerprint"):
 bad=dict(packet); bad[key]=None; bad.pop("packet_fingerprint"); bad["packet_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
 try:b.build(bad,**kwargs);raise AssertionError
 except ProvenancePromotionOutcomeError as e: assert key+"_required" in str(e)
bad=dict(packet); bad["provenance_review_fingerprint"]="4"*64; bad.pop("packet_fingerprint"); bad["packet_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:b.build(bad,**kwargs);raise AssertionError
except ProvenancePromotionOutcomeError as e: assert "provenance_review_fingerprint_mismatch" in str(e)
tam=dict(success); tam["recipe_fingerprint"]="0"*64; assert "outcome_fingerprint_mismatch" in b.verify(tam).reasons
false=dict(legacy_out); false["recipe_provenance_bound"]=True; false["recipe_provenance_checked"]=True; false.pop("outcome_fingerprint"); false["outcome_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); v=b.verify(false); assert "recipe_provenance_fingerprint_required" in v.reasons and "provenance_packet_fingerprint_required" in v.reasons
wrong=dict(success); wrong["provenance_packet_fingerprint"]="5"*64; wrong.pop("outcome_fingerprint"); wrong["outcome_fingerprint"]=hashlib.sha256(c(wrong)).hexdigest(); assert "provenance_packet_fingerprint_mismatch" in b.verify(wrong).reasons
e=b.learning_event(failed); assert e["failed_checks"]==["promotion_release_not_observed"] and e["recipe_fingerprint"]=="f"*64 and "promoter_id" not in json.dumps(e)
print(json.dumps({"bound_packet_lineage_carried_into_outcome":"pass","legacy_outcome_backward_compatible":"pass","failed_outcome_preserves_lineage":"pass","missing_checked_flag_rejected":"pass","missing_lineage_rejected":"pass","review_lineage_enforced":"pass","extended_outcome_tamper_detected":"pass","false_bound_claim_rejected":"pass","packet_fingerprint_lineage_enforced":"pass","privacy_minimised_recipe_learning_event":"pass"},indent=2))
