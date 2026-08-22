import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.learned_promotion_outcome import LearnedPromotionOutcomeRecorder,LearnedPromotionOutcomeError

def canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
checks=["baseline_still_matches","review_fingerprint_still_verifies","request_result_lineage_still_matches","learned_preflight_provenance_still_matches","all_required_tests_remain_passed","no_undeclared_files_in_promotion_diff"]
packet={"schema_version":1,"component_version":"0.64.0","target_version":"0.64.0","baseline_commit":"ae9b953ddc0718836f0448574a47a58317a1f32e","review_fingerprint":"a"*64,"request_fingerprint":"b"*64,"result_fingerprint":"c"*64,"learned_preflight_provenance_bound":True,"learned_preflight_provenance_fingerprint":"d"*64,"learned_recipe_fingerprint":"e"*64,"required_trusted_promoter_checks":checks,"execution_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}
packet["packet_fingerprint"]=hashlib.sha256(canonical(packet)).hexdigest()
kwargs={"promoter_id":"trusted-promoter-v1","observed_baseline_before":packet["baseline_commit"],"expected_head_commit":"f"*40,"observed_ref_after":"f"*40,"operation_results":[{"check_id":x,"status":"passed"} for x in checks],"artifact_name":"ZoeOS_Cognitive_Core_v0.64.0.zip","artifact_sha256":"1"*64,"artifact_observed":True,"release_observed":True,"component_version":"0.64.0"}
rec=LearnedPromotionOutcomeRecorder()
success=rec.build(packet,**kwargs)
assert rec.verify(success).ok and success["promotion_status"]=="succeeded" and success["claims_promoted"] is True
failed_kwargs=dict(kwargs); failed_kwargs["release_observed"]=False
failed=rec.build(packet,**failed_kwargs)
assert rec.verify(failed).ok and failed["promotion_status"]=="failed" and failed["claims_promoted"] is False
check_kwargs=dict(kwargs); check_kwargs["operation_results"]=[{"check_id":x,"status":("failed" if x=="all_required_tests_remain_passed" else "passed")} for x in checks]
check_failed=rec.build(packet,**check_kwargs)
assert rec.verify(check_failed).ok and check_failed["promotion_status"]=="failed"
bad_kwargs=dict(kwargs); bad_kwargs["observed_baseline_before"]="0"*40
try: rec.build(packet,**bad_kwargs); raise AssertionError
except LearnedPromotionOutcomeError as exc: assert "baseline_changed_before_promotion" in str(exc)
bad_kwargs=dict(kwargs); bad_kwargs["operation_results"]=bad_kwargs["operation_results"][:-1]
try: rec.build(packet,**bad_kwargs); raise AssertionError
except LearnedPromotionOutcomeError as exc: assert "missing_check_result:" in str(exc)
tampered=dict(packet); tampered["learned_recipe_fingerprint"]="2"*64
try: rec.build(tampered,**kwargs); raise AssertionError
except LearnedPromotionOutcomeError as exc: assert "packet_fingerprint_mismatch" in str(exc)
changed=dict(success); changed["observed_ref_after"]="3"*40
assert "outcome_fingerprint_mismatch" in rec.verify(changed).reasons
false_success=dict(failed); false_success["promotion_status"]="succeeded"; false_success["claims_promoted"]=True; false_success.pop("outcome_fingerprint"); false_success["outcome_fingerprint"]=hashlib.sha256(canonical(false_success)).hexdigest()
v=rec.verify(false_success); assert "promotion_status_false_claim" in v.reasons and "claims_promoted_false_claim" in v.reasons
event=rec.learning_event(failed)
assert event["failed_checks"]==["promotion_release_not_observed"] and "promoter_id" not in json.dumps(event) and "artifact_name" not in json.dumps(event)
print("v0.64 factual learned promotion outcome smoke: PASS")
