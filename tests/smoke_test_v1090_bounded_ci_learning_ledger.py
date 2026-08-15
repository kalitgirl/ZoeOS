import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.bounded_ci_validation_learning_ledger import BoundedCIValidationLearningLedger as L,BoundedCIValidationLearningLedgerError as E
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def rec(run_id,run_number,sha,conclusion,step=""):
 ident={"run_id":run_id,"run_number":run_number,"head_sha":sha,"workflow_name":"ZoeOS runtime validation","conclusion":conclusion,"failed_step":step}
 r={"schema_version":1,"component_version":"1.08.1","source":"caller_supplied_github_actions_observation","workflow_name":"ZoeOS runtime validation","run_id":run_id,"run_number":run_number,"status":"completed","conclusion":conclusion,"head_sha":sha,"head_branch":"agent/test","failed_step":step,"failure_annotation":"Process completed with exit code 1." if conclusion!="success" else "","outcome":"ci_validation_success" if conclusion=="success" else "ci_validation_failure","lesson_key":"ci_validation_passed" if conclusion=="success" else "ci_failure:"+step,"dedupe_contract":"run_id+run_number+head_sha+workflow_name+conclusion+failed_step","dedupe_key":hashlib.sha256(c(ident)).hexdigest(),"recommended_next_safe_action":"consider_reviewed_next_step" if conclusion=="success" else "inspect_failed_validation_before_next_change","recommended_next_safe_action_advisory_only":True,"commands_executed_by_component":False,"files_modified_by_component":False,"github_writes_performed_by_component":False,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}; r["learning_record_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
real_ok=rec(31897196391,153,"b6597aa80953d26f0df37e43cbfd5aa302b28696","success")
real_fail=rec(31894628585,152,"8d63de108493a7accad71fa1ace609eff3af7dba","failure","Run ZoeOS regression smoke tests")
l=L(capacity=4); assert l.ingest(real_ok).appended; assert l.ingest(real_fail).appended; assert l.ingest(real_fail).duplicate; s=l.summary(); assert s["unique_record_count"]==2 and s["failed_step_counts"]=={"Run ZoeOS regression smoke tests":1} and s["recurring_failure_lessons"]==[] and s["replays_increase_recurrence"] is False
second=rec(31900000001,154,"1"*40,"failure","Run ZoeOS regression smoke tests"); l.ingest(second); s=l.summary(); assert s["failed_step_counts"]=={"Run ZoeOS regression smoke tests":2} and s["recurring_failure_lessons"][0]["distinct_run_count"]==2
conf=dict(real_fail); conf["component_version"]="1.08.2"; conf.pop("learning_record_fingerprint"); conf["learning_record_fingerprint"]=hashlib.sha256(c(conf)).hexdigest()
try: l.ingest(conf); raise AssertionError()
except E as e: assert str(e)=="dedupe_identity_conflict"
l.ingest(rec(31900000002,155,"2"*40,"success"))
try: l.ingest(rec(31900000003,156,"3"*40,"success")); raise AssertionError()
except E as e: assert str(e)=="ledger_capacity_reached"
assert l.ingest(real_fail).duplicate and l.summary()["unique_record_count"]==4
tam=dict(real_ok); tam["conclusion"]="failure"
try: L(capacity=4).ingest(tam); raise AssertionError()
except E as e: assert "learning_record_fingerprint_mismatch" in str(e)
state=l.export_state(); restored=L.restore(state); before=restored.summary(); assert restored.ingest(real_fail).duplicate; after=restored.summary(); assert before["unique_record_count"]==after["unique_record_count"]==4 and before["failed_step_counts"]==after["failed_step_counts"]
bad=dict(state); bad["capacity"]=5
try: L.restore(bad); raise AssertionError()
except E as e: assert str(e)=="state_fingerprint_mismatch"
auth=dict(state); auth["merge_authority"]=True; auth.pop("state_fingerprint"); auth["state_fingerprint"]=hashlib.sha256(c(auth)).hexdigest()
try: L.restore(auth); raise AssertionError()
except E as e: assert str(e)=="merge_authority_must_be_false"
print(json.dumps({"real_success_153_ingests":"pass","real_failure_152_ingests":"pass","exact_replay_is_idempotent":"pass","replay_does_not_increase_recurrence":"pass","distinct_repeated_failure_becomes_recurring_lesson":"pass","dedupe_identity_conflict_rejected":"pass","capacity_fails_closed_without_eviction":"pass","duplicates_still_recognized_at_capacity":"pass","tampered_record_rejected":"pass","export_restore_preserves_replay_protection":"pass","state_tamper_and_authority_escalation_rejected":"pass"},indent=2))
