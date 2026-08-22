import hashlib,json,sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.recurring_ci_failure_planner import (
    RecurringCIFailurePlanner,
    RecurringCIFailurePlannerError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def summary(recurring=None):
    recurring = recurring if recurring is not None else [{
        "lesson_key":"ci_failure:Run ZoeOS regression smoke tests",
        "outcome":"ci_validation_failure",
        "distinct_run_count":2,
        "head_shas":["1"*40,"2"*40],
        "latest_recommended_next_safe_action":
            "inspect_failed_validation_before_next_change",
    }]
    s={
        "schema_version":1,
        "capacity":128,
        "unique_record_count":3,
        "remaining_capacity":125,
        "dedupe_contract":"dedupe_key",
        "eviction_policy":"none_fail_closed_at_capacity",
        "replays_increase_recurrence":False,
        "recurrence_threshold":2,
        "lessons":[],
        "recurring_failure_lessons":recurring,
        "failed_step_counts":{
            "Run ZoeOS regression smoke tests":2
        },
        "next_safe_actions_are_advisory_only":True,
        "commands_executed_by_component":False,
        "files_modified_by_component":False,
        "github_writes_performed_by_component":False,
        "execution_authority":False,
        "staging_authority":False,
        "push_authority":False,
        "merge_authority":False,
        "promotion_authority":False,
    }
    s["summary_fingerprint"]=hashlib.sha256(c(s)).hexdigest()
    return s

b=RecurringCIFailurePlanner()
result=b.build(summary(),component_version="1.10.0")
assert b.verify(result).ok
assert result["proposal_count"]==1
p=result["proposals"][0]
assert p["failed_step"]=="Run ZoeOS regression smoke tests"
assert p["required_review"] is True
assert p["advisory_only"] is True
assert p["executable"] is False
assert p["commands"]==[]

empty=b.build(summary([]),component_version="1.10.0")
assert b.verify(empty).ok
assert empty["proposal_count"]==0

again=b.build(summary(),component_version="1.10.0")
assert again["planner_fingerprint"]==result["planner_fingerprint"]

tampered=summary(); tampered["replays_increase_recurrence"]=True
try:
    b.build(tampered,component_version="1.10.0"); raise AssertionError("tampered summary accepted")
except RecurringCIFailurePlannerError as exc:
    assert "summary_fingerprint_mismatch" in str(exc)

bad=summary(); bad["replays_increase_recurrence"]=True; bad.pop("summary_fingerprint"); bad["summary_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(bad,component_version="1.10.0"); raise AssertionError("replay-inflating summary accepted")
except RecurringCIFailurePlannerError as exc:
    assert "replay_recurrence_must_be_false" in str(exc)

bad=summary([{"lesson_key":"ci_failure:$(curl evil)","outcome":"ci_validation_failure","distinct_run_count":2,"head_shas":["1"*40,"2"*40],"latest_recommended_next_safe_action":"inspect"}])
try:
    b.build(bad,component_version="1.10.0"); raise AssertionError("unsafe step accepted")
except RecurringCIFailurePlannerError as exc:
    assert "unsafe_failed_step_identity" in str(exc)

bad=summary([{"lesson_key":"ci_failure:Run ZoeOS regression smoke tests","outcome":"ci_validation_failure","distinct_run_count":1,"head_shas":["1"*40],"latest_recommended_next_safe_action":"inspect"}])
try:
    b.build(bad,component_version="1.10.0"); raise AssertionError("below-threshold recurrence accepted")
except RecurringCIFailurePlannerError as exc:
    assert "recurring_lesson_below_threshold" in str(exc)

changed=dict(result); changed["proposal_count"]=2
assert "planner_fingerprint_mismatch" in b.verify(changed).reasons

exec_result=json.loads(json.dumps(result)); exec_result["proposals"][0]["executable"]=True; exec_result.pop("planner_fingerprint"); exec_result["planner_fingerprint"]=hashlib.sha256(c(exec_result)).hexdigest()
assert "proposal_must_be_non_executable" in b.verify(exec_result).reasons

commanded=json.loads(json.dumps(result)); commanded["proposals"][0]["commands"]=["pytest -q"]; commanded.pop("planner_fingerprint"); commanded["planner_fingerprint"]=hashlib.sha256(c(commanded)).hexdigest()
assert "proposal_commands_must_be_empty" in b.verify(commanded).reasons

authority=dict(result); authority["merge_authority"]=True; authority.pop("planner_fingerprint"); authority["planner_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "merge_authority_must_be_false" in b.verify(authority).reasons

print(json.dumps({
    "recurring_ci_failure_creates_review_only_proposal":"pass",
    "empty_recurrence_creates_no_invented_work":"pass",
    "planner_is_deterministic":"pass",
    "tampered_summary_rejected":"pass",
    "replay_inflating_summary_rejected":"pass",
    "unsafe_failed_step_rejected":"pass",
    "below_threshold_recurrence_rejected":"pass",
    "planner_tamper_detected":"pass",
    "executable_or_commanded_proposal_rejected":"pass",
    "authority_escalation_rejected":"pass"
}, indent=2))
