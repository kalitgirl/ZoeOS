import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.bounded_recurring_lesson_planner import BoundedRecurringLessonPlanner as Planner,BoundedRecurringLessonPlannerError as E

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def summary():
 s={"schema_version":1,"capacity":128,"unique_event_count":7,"remaining_capacity":121,"dedupe_contract":"dedupe_key","eviction_policy":"none_fail_closed_at_capacity","replays_increase_recurrence":False,
    "lessons":[],"recurring_lessons":[
      {"lesson_key":"validated_self_change_failed:smoke","outcome":"validation_failure","distinct_event_count":3,"latest_next_safe_action":"prepare_regression_review"},
      {"lesson_key":"validated_self_change_failed:compile,smoke","outcome":"validation_failure","distinct_event_count":2,"latest_next_safe_action":"prepare_regression_review"},
      {"lesson_key":"validated_self_change_passed","outcome":"validation_success","distinct_event_count":4,"latest_next_safe_action":"prepare_reviewed_promotion_result"}],
    "failed_test_counts":{"compile":2,"smoke":5},"next_safe_actions_are_advisory_only":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
 s["summary_fingerprint"]=hashlib.sha256(c(s)).hexdigest(); return s

p=Planner(max_proposals=2,minimum_recurrence=2); s=summary(); out=p.propose(s,component_version="1.04.0")
assert p.verify(out).ok
assert out["proposal_count"]==2
assert out["proposals"][0]["lesson_key"]=="validated_self_change_failed:smoke"
assert out["proposals"][0]["focus_test_ids"]==["smoke"]
assert out["proposals"][1]["focus_test_ids"]==["compile","smoke"]
assert all(x["required_review"] is True and x["advisory_only"] is True and x["executable"] is False for x in out["proposals"])
assert all("validated_self_change_passed" not in x["lesson_key"] for x in out["proposals"])

out2=p.propose(summary(),component_version="1.04.0")
assert out["planner_fingerprint"]==out2["planner_fingerprint"]

one=Planner(max_proposals=1).propose(summary(),component_version="1.04.0")
assert one["proposal_count"]==1 and one["candidate_count"]==2

high=Planner(minimum_recurrence=3).propose(summary(),component_version="1.04.0")
assert high["proposal_count"]==1

bad=summary(); bad["failed_test_counts"]["smoke"]=99
try: p.propose(bad,component_version="1.04.0"); raise AssertionError("tampered summary accepted")
except E as exc: assert "summary_fingerprint_mismatch" in str(exc)

for mut,needle in [
 (lambda x:x.update({"replays_increase_recurrence":True}),"replay_recurrence_policy_must_be_false"),
 (lambda x:x.update({"eviction_policy":"fifo"}),"fail_closed_eviction_policy_required"),
 (lambda x:x.update({"merge_authority":True}),"merge_authority_must_be_false")]:
 bad=summary(); mut(bad); bad.pop("summary_fingerprint"); bad["summary_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
 try: p.propose(bad,component_version="1.04.0"); raise AssertionError("unsafe summary accepted")
 except E as exc: assert needle in str(exc)

bad=summary(); bad["recurring_lessons"][0]["lesson_key"]="validated_self_change_failed:smoke;rm -rf /"; bad.pop("summary_fingerprint"); bad["summary_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: p.propose(bad,component_version="1.04.0"); raise AssertionError("unsafe test id accepted")
except E as exc: assert "unsafe_test_id" in str(exc)

changed=dict(out); changed["proposal_count"]=9
assert "planner_fingerprint_mismatch" in p.verify(changed).reasons
escalated=json.loads(json.dumps(out)); escalated["proposals"][0]["executable"]=True; escalated.pop("planner_fingerprint"); escalated["planner_fingerprint"]=hashlib.sha256(c(escalated)).hexdigest()
assert any(x.startswith("proposal_executable_must_be_false") for x in p.verify(escalated).reasons)

print(json.dumps({
 "sealed_v103_summary_produces_bounded_proposals":"pass",
 "recurring_failures_only":"pass",
 "success_lessons_ignored":"pass",
 "review_advisory_non_executable_contract":"pass",
 "deterministic_planner_fingerprint":"pass",
 "proposal_limit_enforced":"pass",
 "minimum_recurrence_enforced":"pass",
 "tampered_or_unsafe_summary_rejected":"pass",
 "unsafe_test_identity_rejected":"pass",
 "result_tamper_and_executable_escalation_rejected":"pass"},indent=2))
