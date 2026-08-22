import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.ci_validation_learning_record import CIValidationLearningRecord,CIValidationLearningRecordError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
b=CIValidationLearningRecord()
obs={"run_id":31894628585,"run_number":152,"workflow_name":"ZoeOS runtime validation","status":"completed","conclusion":"failure","head_sha":"8d63de108493a7accad71fa1ace609eff3af7dba","head_branch":"agent/cognitive-v1.08-approved-preflight-inspection","failed_step":"Run ZoeOS regression smoke tests","failure_annotation":"Process completed with exit code 1.","commands_executed_by_component":False,"files_modified_by_component":False,"github_writes_performed_by_component":False}
r=b.build(obs,component_version="1.08.1")
assert b.verify(r).ok
assert r["outcome"]=="ci_validation_failure"
assert r["lesson_key"]=="ci_failure:Run ZoeOS regression smoke tests"
r2=b.build(obs,component_version="1.08.1")
assert r2["dedupe_key"]==r["dedupe_key"] and r2["learning_record_fingerprint"]==r["learning_record_fingerprint"]
s=dict(obs); s.update({"run_id":31891877064,"run_number":151,"conclusion":"success","head_sha":"7b19a3799506a927795720e1c872c15c43fa6095","head_branch":"agent/cognitive-v1.07-review-bound-regression-draft-preflight","failed_step":"","failure_annotation":""})
sr=b.build(s,component_version="1.08.1"); assert b.verify(sr).ok and sr["outcome"]=="ci_validation_success" and sr["dedupe_key"]!=r["dedupe_key"]
for mutate,needle in [
 (lambda x:x.update({"status":"in_progress"}),"status_must_be_completed"),
 (lambda x:x.update({"failed_step":""}),"failed_step_required_for_failure"),
 (lambda x:x.update({"github_writes_performed_by_component":True}),"github_writes_performed_by_component_must_be_false")]:
    x=dict(obs); mutate(x)
    try: b.build(x,component_version="1.08.1"); raise AssertionError("unsafe observation accepted")
    except CIValidationLearningRecordError as e: assert needle in str(e)
changed=dict(r); changed["failed_step"]="Checkout"; assert "learning_record_fingerprint_mismatch" in b.verify(changed).reasons
false_success=dict(r); false_success["outcome"]="ci_validation_success"; false_success.pop("learning_record_fingerprint"); false_success["learning_record_fingerprint"]=hashlib.sha256(c(false_success)).hexdigest(); assert "outcome_false_claim" in b.verify(false_success).reasons
authority=dict(r); authority["merge_authority"]=True; authority.pop("learning_record_fingerprint"); authority["learning_record_fingerprint"]=hashlib.sha256(c(authority)).hexdigest(); assert "merge_authority_must_be_false" in b.verify(authority).reasons
print(json.dumps({"real_failed_run_becomes_sealed_lesson":"pass","exact_replay_dedupes_deterministically":"pass","different_run_is_distinct_evidence":"pass","successful_run_gets_success_outcome":"pass","incomplete_run_rejected":"pass","failure_without_failed_step_rejected":"pass","component_side_github_write_claim_rejected":"pass","record_tamper_detected":"pass","false_success_claim_rejected":"pass","authority_escalation_rejected":"pass"},indent=2))
