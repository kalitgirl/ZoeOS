import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.recurring_investigation_finding_planner import RecurringInvestigationFindingPlanner as Planner,RecurringInvestigationFindingPlannerError as Error

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def summary(recurring=None):
    recurring = recurring if recurring is not None else [{
        "finding_id":"smoke-regression-contract",
        "distinct_result_count":2,
        "investigation_ids":["ci-investigation:regression-smoke"],
        "plan_fingerprints":["1"*64,"2"*64],
        "latest_evidence":"Two distinct investigations confirmed the same contract failure.",
    }]
    s={"schema_version":1,"capacity":128,"unique_result_count":3,"remaining_capacity":125,"dedupe_contract":"dedupe_key","eviction_policy":"none_fail_closed_at_capacity","replays_increase_recurrence":False,"recurrence_threshold":2,"overall_finding_counts":{"confirmed_issue":2,"no_issue_found":1},"confirmed_finding_patterns":[],"recurring_confirmed_findings":recurring,"next_safe_actions_are_advisory_only":True,"commands_executed_by_component":False,"files_modified_by_component":False,"github_writes_performed_by_component":False,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
    s["summary_fingerprint"]=hashlib.sha256(c(s)).hexdigest(); return s

p=Planner(); result=p.build(summary(),component_version="1.15.0")
assert p.verify(result).ok and result["proposal_count"]==1
proposal=result["proposals"][0]
assert proposal["finding_id"]=="smoke-regression-contract"
assert proposal["required_review"] is True and proposal["advisory_only"] is True
assert proposal["executable"] is False and proposal["commands"]==[] and proposal["touched_files"]==[]
empty=p.build(summary([]),component_version="1.15.0"); assert empty["proposal_count"]==0 and p.verify(empty).ok
again=p.build(summary(),component_version="1.15.0"); assert again["planner_fingerprint"]==result["planner_fingerprint"]

bad=summary(); bad["replays_increase_recurrence"]=True
try: p.build(bad,component_version="1.15.0"); raise AssertionError("tampered summary accepted")
except Error as e: assert "summary_fingerprint_mismatch" in str(e)
bad=summary(); bad["replays_increase_recurrence"]=True; bad.pop("summary_fingerprint"); bad["summary_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: p.build(bad,component_version="1.15.0"); raise AssertionError("replay inflation accepted")
except Error as e: assert "replay_recurrence_must_be_false" in str(e)
bad=summary([{"finding_id":"../../evil","distinct_result_count":2,"investigation_ids":["x"],"plan_fingerprints":["1"*64,"2"*64],"latest_evidence":"x"}])
try: p.build(bad,component_version="1.15.0"); raise AssertionError("unsafe id accepted")
except Error as e: assert "unsafe_finding_id" in str(e)
bad=summary([{"finding_id":"smoke-regression-contract","distinct_result_count":1,"investigation_ids":["x"],"plan_fingerprints":["1"*64],"latest_evidence":"x"}])
try: p.build(bad,component_version="1.15.0"); raise AssertionError("below threshold accepted")
except Error as e: assert "recurring_finding_below_threshold" in str(e)
bad=summary([{"finding_id":"smoke-regression-contract","distinct_result_count":2,"investigation_ids":["x"],"plan_fingerprints":["1"*64],"latest_evidence":"x"}])
try: p.build(bad,component_version="1.15.0"); raise AssertionError("single plan recurrence accepted")
except Error as e: assert "distinct_plan_fingerprints_required" in str(e)
changed=dict(result); changed["proposal_count"]=9; assert "planner_fingerprint_mismatch" in p.verify(changed).reasons
exec_r=json.loads(json.dumps(result)); exec_r["proposals"][0]["executable"]=True; exec_r.pop("planner_fingerprint"); exec_r["planner_fingerprint"]=hashlib.sha256(c(exec_r)).hexdigest(); assert "proposal_must_be_non_executable" in p.verify(exec_r).reasons
cmd=json.loads(json.dumps(result)); cmd["proposals"][0]["commands"]=["pytest -q"]; cmd.pop("planner_fingerprint"); cmd["planner_fingerprint"]=hashlib.sha256(c(cmd)).hexdigest(); assert "proposal_commands_must_be_empty" in p.verify(cmd).reasons
files=json.loads(json.dumps(result)); files["proposals"][0]["touched_files"]=["foo.py"]; files.pop("planner_fingerprint"); files["planner_fingerprint"]=hashlib.sha256(c(files)).hexdigest(); assert "proposal_touched_files_must_be_empty" in p.verify(files).reasons
auth=dict(result); auth["merge_authority"]=True; auth.pop("planner_fingerprint"); auth["planner_fingerprint"]=hashlib.sha256(c(auth)).hexdigest(); assert "merge_authority_must_be_false" in p.verify(auth).reasons
print(json.dumps({"recurring_confirmed_finding_creates_review_only_fix_hypothesis":"pass","empty_recurrence_creates_no_invented_work":"pass","planner_is_deterministic":"pass","tampered_summary_rejected":"pass","replay_inflation_rejected":"pass","unsafe_finding_id_rejected":"pass","below_threshold_recurrence_rejected":"pass","distinct_plan_support_required":"pass","planner_tamper_detected":"pass","executable_command_file_or_authority_escalation_rejected":"pass"},indent=2))
