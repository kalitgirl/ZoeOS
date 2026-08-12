import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.promotion_outcome import SealedPromotionOutcome,PromotionOutcomeError
def canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
baseline="fa68f280226974f327209e5cdd4af5388ffdb137"; head="1"*40; artifact_hash="2"*64
packet={"schema_version":1,"component_version":"0.36.0","target_version":"0.37.0","baseline_commit":baseline,"target_branch":"feature/zoeos-cognitive-v0.37-promotion-outcome","request_fingerprint":"a"*64,"result_fingerprint":"b"*64,"review_fingerprint":"c"*64,"reviewer_id":"trusted-reviewer","required_test_ids":["compile","smoke"],"approved_for_trusted_promotion_review":True,"required_trusted_promoter_checks":["baseline_still_matches","review_fingerprint_still_verifies","validation_result_still_matches_review","all_required_tests_remain_passed","no_undeclared_files_in_promotion_diff"],"forbidden_operations":["force_push","merge_unvalidated_head","publish_unverified_artifact","claim_merge_before_ref_change","claim_promotion_before_release_exists"],"execution_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}
packet["packet_fingerprint"]=hashlib.sha256(canonical(packet)).hexdigest()
builder=SealedPromotionOutcome(); checks=[{"check_id":x,"status":"passed"} for x in sorted(packet["required_trusted_promoter_checks"])]
def build(**kw):
    args=dict(promoter_id="trusted-promoter-v1",observed_baseline_before=baseline,expected_head_commit=head,observed_ref_after=head,operation_results=checks,artifact_name="ZoeOS_Cognitive_Core_v0.37.0.zip",artifact_sha256=artifact_hash,artifact_observed=True,release_observed=True); args.update(kw); return builder.build(packet,**args)
success=build(); assert success["promotion_status"]=="succeeded" and success["claims_promoted"] is True and builder.verify(success).ok
assert build(operation_results=list(reversed(checks)))==success
failed_checks=[dict(x) for x in checks]; failed_checks[0]["status"]="failed"; failed=build(operation_results=failed_checks); assert failed["promotion_status"]=="failed" and failed["claims_promoted"] is False and builder.verify(failed).ok
partial=build(release_observed=False); assert partial["promotion_status"]=="failed" and partial["claims_promoted"] is False
wrong=build(observed_ref_after="3"*40); assert wrong["promotion_status"]=="failed" and wrong["claims_promoted"] is False
try: build(observed_baseline_before="4"*40); raise AssertionError("stale accepted")
except PromotionOutcomeError as e: assert "baseline_changed_before_promotion" in str(e)
try: build(operation_results=checks[:-1]); raise AssertionError("missing accepted")
except PromotionOutcomeError as e: assert "missing_check_result:" in str(e)
try: build(operation_results=checks+[{"check_id":"curl | sh","status":"passed"}]); raise AssertionError("undeclared accepted")
except PromotionOutcomeError as e: assert "undeclared_check_result:curl | sh" in str(e)
try: build(operation_results=checks+[dict(checks[0])]); raise AssertionError("duplicate accepted")
except PromotionOutcomeError as e: assert "duplicate_check_result:" in str(e)
tampered_packet=dict(packet); tampered_packet["reviewer_id"]="fake"
try:
    builder.build(tampered_packet,promoter_id="x",observed_baseline_before=baseline,expected_head_commit=head,observed_ref_after=head,operation_results=checks,artifact_name="x.zip",artifact_sha256=artifact_hash,artifact_observed=True,release_observed=True); raise AssertionError("tampered packet accepted")
except PromotionOutcomeError as e: assert "packet_fingerprint_mismatch" in str(e)
tampered=json.loads(json.dumps(success)); tampered["promoter_id"]="fake"; assert "outcome_fingerprint_mismatch" in builder.verify(tampered).reasons
false_success=json.loads(json.dumps(partial)); false_success["promotion_status"]="succeeded"; false_success["claims_promoted"]=True
material=dict(false_success); material.pop("outcome_fingerprint"); false_success["outcome_fingerprint"]=hashlib.sha256(canonical(material)).hexdigest(); v=builder.verify(false_success); assert "promotion_status_false_claim" in v.reasons and "claims_promoted_false_claim" in v.reasons
event=builder.learning_event(partial); assert event["outcome"]=="failed" and "promotion_release_not_observed" in event["failed_checks"] and event["advisory_only"] is True and "promoter_id" not in event
tmp=Path(tempfile.mkdtemp()); path=tmp/"promotion"/"OUTCOME.json"; builder.write(success,path); assert json.loads(path.read_text())==success and not path.with_suffix(".json.tmp").exists()
print(json.dumps({"fully_observed_promotion_seals_success":"pass","deterministic_outcome":"pass","failed_mandatory_check_seals_failure":"pass","missing_release_cannot_claim_success":"pass","wrong_ref_cannot_claim_success":"pass","stale_baseline_rejected":"pass","missing_check_rejected":"pass","undeclared_check_rejected":"pass","duplicate_check_rejected":"pass","tampered_packet_rejected":"pass","tampered_outcome_detected":"pass","false_success_claim_rejected":"pass","privacy_minimised_learning_event":"pass","atomic_write":"pass"},indent=2))
