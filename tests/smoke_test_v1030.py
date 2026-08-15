import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.bounded_validation_learning_ledger import (
    BoundedValidationLearningLedger,
    BoundedValidationLearningLedgerError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def event(validation_fp, lesson, failures):
    outcome="validation_failure" if failures else "validation_success"
    ident={
        "validation_result_fingerprint":validation_fp,
        "outcome":outcome,
        "failed_test_ids":list(failures),
    }
    e={
        "schema_version":1,
        "component_version":"1.02.0",
        "source":"proof_bound_validation_result",
        "validation_result_fingerprint":validation_fp,
        "request_fingerprint":"a"*64,
        "proof_bound_stage_readiness_fingerprint":"b"*64,
        "proof_bound_preflight_provenance_fingerprint":"c"*64,
        "evidence_fingerprint":"d"*64,
        "distinct_recurrence_proof_fingerprint":"e"*64,
        "learned_recipe_fingerprint":"f"*64,
        "baseline_commit":"c47a104e1a6e1d8a8e25ae1bba317e14d3a04f9d",
        "snapshot_fingerprint":"1"*64,
        "outcome":outcome,
        "lesson_key":lesson,
        "failed_test_ids":list(failures),
        "dedupe_contract":
            "validation_result_fingerprint+outcome+failed_test_ids",
        "dedupe_key":hashlib.sha256(c(ident)).hexdigest(),
        "next_safe_action":
            "prepare_regression_review" if failures
            else "prepare_reviewed_promotion_result",
        "next_safe_action_advisory_only":True,
        "execution_authority":False,
        "staging_authority":False,
        "push_authority":False,
        "merge_authority":False,
        "promotion_authority":False,
    }
    e["learning_event_fingerprint"]=hashlib.sha256(c(e)).hexdigest()
    return e

ledger=BoundedValidationLearningLedger(capacity=3)
e1=event("2"*64,"validated_self_change_failed:smoke",["smoke"])
e2=event("3"*64,"validated_self_change_failed:smoke",["smoke"])
e3=event("4"*64,"validated_self_change_passed",[])

r1=ledger.ingest(e1)
assert r1.appended is True and r1.duplicate is False
r1b=ledger.ingest(e1)
assert r1b.appended is False and r1b.duplicate is True
assert r1b.sequence==r1.sequence
assert ledger.summary()["unique_event_count"]==1

ledger.ingest(e2)
summary=ledger.summary()
assert summary["unique_event_count"]==2
assert summary["failed_test_counts"]=={"smoke":2}
assert summary["recurring_lessons"][0]["lesson_key"]=="validated_self_change_failed:smoke"
assert summary["recurring_lessons"][0]["distinct_event_count"]==2
assert summary["replays_increase_recurrence"] is False

ledger.ingest(e3)
assert ledger.summary()["unique_event_count"]==3
try:
    ledger.ingest(event("5"*64,"validated_self_change_failed:compile",["compile"]))
    raise AssertionError("capacity overflow accepted")
except BoundedValidationLearningLedgerError as exc:
    assert str(exc)=="ledger_capacity_reached"

dup=ledger.ingest(e1)
assert dup.duplicate is True
assert ledger.summary()["unique_event_count"]==3

conflict=dict(e1)
conflict["component_version"]="1.02.1"
conflict.pop("learning_event_fingerprint")
conflict["learning_event_fingerprint"]=hashlib.sha256(c(conflict)).hexdigest()
try:
    ledger.ingest(conflict)
    raise AssertionError("dedupe conflict accepted")
except BoundedValidationLearningLedgerError as exc:
    assert str(exc)=="dedupe_identity_conflict"

tampered=dict(e2)
tampered["lesson_key"]="invented"
try:
    BoundedValidationLearningLedger(capacity=3).ingest(tampered)
    raise AssertionError("tampered event accepted")
except BoundedValidationLearningLedgerError as exc:
    assert "learning_event_fingerprint_mismatch" in str(exc)

state=ledger.export_state()
restored=BoundedValidationLearningLedger.restore(state)
before=restored.summary()
replay=restored.ingest(e2)
after=restored.summary()
assert replay.duplicate is True
assert before["unique_event_count"]==after["unique_event_count"]==3
assert before["failed_test_counts"]==after["failed_test_counts"]

bad=dict(state)
bad["capacity"]=4
try:
    BoundedValidationLearningLedger.restore(bad)
    raise AssertionError("tampered state accepted")
except BoundedValidationLearningLedgerError as exc:
    assert str(exc)=="state_fingerprint_mismatch"

authority=dict(state)
authority["merge_authority"]=True
authority.pop("state_fingerprint")
authority["state_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
try:
    BoundedValidationLearningLedger.restore(authority)
    raise AssertionError("authority escalation accepted")
except BoundedValidationLearningLedgerError as exc:
    assert str(exc)=="merge_authority_must_be_false"

print(json.dumps({
    "unique_learning_event_appends":"pass",
    "replay_is_idempotent":"pass",
    "replay_does_not_increase_recurrence":"pass",
    "recurring_failure_pattern_summarized":"pass",
    "capacity_fails_closed_without_eviction":"pass",
    "duplicates_still_recognized_at_capacity":"pass",
    "dedupe_identity_conflict_rejected":"pass",
    "tampered_learning_event_rejected":"pass",
    "export_restore_preserves_replay_protection":"pass",
    "state_tamper_and_authority_escalation_rejected":"pass"
},indent=2))
