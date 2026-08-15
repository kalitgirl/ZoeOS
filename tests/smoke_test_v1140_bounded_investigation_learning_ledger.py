import hashlib,json,sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.bounded_investigation_learning_ledger import (
    BoundedInvestigationLearningLedger,
    BoundedInvestigationLearningLedgerError,
)

def canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def result(plan_fp, finding_id, status, evidence):
    findings=[{
        "finding_id":finding_id,
        "status":status,
        "evidence":evidence,
    }]
    overall=(
        "confirmed_issue" if status=="confirmed"
        else "no_issue_found" if status=="not_found"
        else "inconclusive"
    )
    identity={
        "investigation_plan_fingerprint":plan_fp,
        "findings":findings,
        "overall_finding":overall,
    }
    r={
        "schema_version":1,
        "component_version":"1.13.0",
        "source":"ci_investigation_plan",
        "investigation_plan_fingerprint":plan_fp,
        "review_binding_fingerprint":"a"*64,
        "planner_fingerprint":"b"*64,
        "summary_fingerprint":"c"*64,
        "proposal_fingerprint":"d"*64,
        "trusted_investigation_catalog_fingerprint":"e"*64,
        "investigation_id":"ci-investigation:regression-smoke",
        "failed_step":"Run ZoeOS regression smoke tests",
        "findings":findings,
        "overall_finding":overall,
        "recommended_next_safe_action":
            "prepare_reviewable_fix_hypothesis"
            if overall=="confirmed_issue"
            else "close_investigation_without_change"
            if overall=="no_issue_found"
            else "request_more_observation",
        "recommended_next_safe_action_advisory_only":True,
        "observation_only":True,
        "commands_executed_by_component":False,
        "files_modified_by_component":False,
        "github_writes_performed_by_component":False,
        "execution_authority":False,
        "staging_authority":False,
        "push_authority":False,
        "merge_authority":False,
        "promotion_authority":False,
        "claims_modified_code":False,
        "claims_executed":False,
        "claims_staged":False,
        "claims_pushed":False,
        "claims_merged":False,
        "claims_promoted":False,
    }
    r["dedupe_key"]=hashlib.sha256(canonical(identity)).hexdigest()
    r["investigation_result_fingerprint"]=hashlib.sha256(canonical(r)).hexdigest()
    return r

ledger=BoundedInvestigationLearningLedger(capacity=4)
r1=result("1"*64,"smoke-regression-contract","confirmed","Observed failure in smoke regression contract.")
r2=result("2"*64,"smoke-regression-contract","confirmed","Second distinct plan confirmed the same finding.")
r3=result("3"*64,"workflow-drift","not_found","No workflow drift observed.")

first=ledger.ingest(r1)
assert first.appended is True and first.duplicate is False

replay=ledger.ingest(r1)
assert replay.appended is False and replay.duplicate is True
assert ledger.summary()["unique_result_count"]==1
assert ledger.summary()["recurring_confirmed_findings"]==[]

ledger.ingest(r2)
summary=ledger.summary()
assert summary["unique_result_count"]==2
assert len(summary["recurring_confirmed_findings"])==1
assert summary["recurring_confirmed_findings"][0]["finding_id"]=="smoke-regression-contract"
assert summary["recurring_confirmed_findings"][0]["distinct_result_count"]==2
assert summary["replays_increase_recurrence"] is False

ledger.ingest(r3)
assert ledger.summary()["overall_finding_counts"]=={
    "confirmed_issue":2,
    "no_issue_found":1,
}

conflict=dict(r1)
conflict["component_version"]="1.13.1"
conflict.pop("investigation_result_fingerprint")
conflict["investigation_result_fingerprint"]=hashlib.sha256(canonical(conflict)).hexdigest()
try:
    ledger.ingest(conflict)
    raise AssertionError("dedupe identity conflict accepted")
except BoundedInvestigationLearningLedgerError as exc:
    assert str(exc)=="dedupe_identity_conflict"

r4=result("4"*64,"artifact-gap","inconclusive","More evidence required.")
ledger.ingest(r4)
try:
    ledger.ingest(result("5"*64,"another-root-cause","confirmed","Distinct evidence."))
    raise AssertionError("capacity overflow accepted")
except BoundedInvestigationLearningLedgerError as exc:
    assert str(exc)=="ledger_capacity_reached"

dup=ledger.ingest(r1)
assert dup.duplicate is True
assert ledger.summary()["unique_result_count"]==4

tampered=dict(r2)
tampered["overall_finding"]="no_issue_found"
try:
    BoundedInvestigationLearningLedger(capacity=4).ingest(tampered)
    raise AssertionError("tampered result accepted")
except BoundedInvestigationLearningLedgerError as exc:
    assert "investigation_result_fingerprint_mismatch" in str(exc)

state=ledger.export_state()
restored=BoundedInvestigationLearningLedger.restore(state)
before=restored.summary()
restored_replay=restored.ingest(r2)
after=restored.summary()
assert restored_replay.duplicate is True
assert before["unique_result_count"]==after["unique_result_count"]==4
assert before["recurring_confirmed_findings"]==after["recurring_confirmed_findings"]

bad=dict(state)
bad["capacity"]=5
try:
    BoundedInvestigationLearningLedger.restore(bad)
    raise AssertionError("tampered state accepted")
except BoundedInvestigationLearningLedgerError as exc:
    assert str(exc)=="state_fingerprint_mismatch"

authority=dict(state)
authority["merge_authority"]=True
authority.pop("state_fingerprint")
authority["state_fingerprint"]=hashlib.sha256(canonical(authority)).hexdigest()
try:
    BoundedInvestigationLearningLedger.restore(authority)
    raise AssertionError("authority escalation accepted")
except BoundedInvestigationLearningLedgerError as exc:
    assert str(exc)=="merge_authority_must_be_false"

print(json.dumps({
    "unique_investigation_result_appends":"pass",
    "exact_replay_is_idempotent":"pass",
    "replay_does_not_increase_recurrence":"pass",
    "distinct_confirmed_results_form_recurrence":"pass",
    "nonconfirmed_results_do_not_form_confirmed_recurrence":"pass",
    "dedupe_identity_conflict_rejected":"pass",
    "capacity_fails_closed_without_eviction":"pass",
    "duplicates_still_recognized_at_capacity":"pass",
    "tampered_result_rejected":"pass",
    "export_restore_preserves_replay_protection":"pass",
    "state_tamper_and_authority_escalation_rejected":"pass"
},indent=2))
