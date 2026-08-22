import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.evolution_outcome_journal_hook import (
    EvolutionOutcomeJournalHook,
    EvolutionOutcomeJournalHookError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

g=EvolutionOutcomeJournalHook()

success=g.record(
    change_id="cognitive-v1.21.5.5.19.40",
    component="Zoe Cognitive Core",
    from_version="1.21.5.5.19.39",
    to_version="1.21.5.5.19.40",
    outcome="success",
    evidence_quality=1.0,
    confidence_before=0.70,
    tests_run=["behavioral smoke","python compile","json parse","zip crc"],
    lesson="Verified changes should become learning evidence only after tests pass.",
    next_safe_step="Feed journal entries into bounded evolution proposal ranking.",
    component_version="1.21.5.5.19.40",
)
assert g.verify(success).ok
assert success["confidence_after"] == 0.78
assert success["learning_signal_ready"] is True
assert success["code_modified"] is False

failure=g.record(
    change_id="example-failure",
    component="Zoe Cognitive Core",
    from_version="1",
    to_version="2",
    outcome="failure",
    evidence_quality=0.8,
    confidence_before=0.70,
    tests_run=["behavioral smoke"],
    failed_checks=["hash mismatch"],
    lesson="Hash mismatches should reduce confidence in similar changes.",
    next_safe_step="Repair the hash-bound evidence and rerun tests.",
    component_version="1.21.5.5.19.40",
)
assert g.verify(failure).ok
assert failure["confidence_after"] == 0.58

rollback=g.record(
    change_id="example-rollback",
    component="Zoe Cognitive Core",
    from_version="1",
    to_version="2",
    outcome="rollback",
    evidence_quality=1.0,
    confidence_before=0.70,
    tests_run=["integration smoke"],
    failed_checks=["regression"],
    rollback_performed=True,
    lesson="A rollback is a stronger negative learning signal than a normal failure.",
    next_safe_step="Choose a smaller reversible change.",
    component_version="1.21.5.5.19.40",
)
assert g.verify(rollback).ok
assert rollback["confidence_after"] == 0.48

same=g.record(
    change_id="cognitive-v1.21.5.5.19.40",
    component="Zoe Cognitive Core",
    from_version="1.21.5.5.19.39",
    to_version="1.21.5.5.19.40",
    outcome="success",
    evidence_quality=1.0,
    confidence_before=0.70,
    tests_run=["behavioral smoke","python compile","json parse","zip crc"],
    lesson="Verified changes should become learning evidence only after tests pass.",
    next_safe_step="Feed journal entries into bounded evolution proposal ranking.",
    component_version="1.21.5.5.19.40",
)
assert same["evolution_journal_fingerprint"] == success["evolution_journal_fingerprint"]

try:
    g.record(
        change_id="bad",
        component="x",
        from_version="1",
        to_version="2",
        outcome="failure",
        evidence_quality=1,
        confidence_before=0.5,
        tests_run=["test"],
        failed_checks=[],
        lesson="x",
        next_safe_step="y",
        component_version="1.21.5.5.19.40",
    )
    raise AssertionError
except EvolutionOutcomeJournalHookError as exc:
    assert "failure_requires_failed_checks" in str(exc)

try:
    g.record(
        change_id="bad",
        component="x",
        from_version="1",
        to_version="2",
        outcome="success",
        evidence_quality=1,
        confidence_before=0.5,
        tests_run=["test"],
        rollback_performed=True,
        lesson="x",
        next_safe_step="y",
        component_version="1.21.5.5.19.40",
    )
    raise AssertionError
except EvolutionOutcomeJournalHookError as exc:
    assert "success_cannot_claim_rollback" in str(exc)

changed=dict(success)
changed["lesson"]="tampered"
assert "evolution_journal_fingerprint_mismatch" in g.verify(changed).reasons

false=dict(success)
false["project_command_executed"]=True
false.pop("evolution_journal_fingerprint")
false["evolution_journal_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "project_command_executed_must_be_false" in g.verify(false).reasons

print(json.dumps({
    "success_learning_signal":"pass",
    "failure_learning_signal":"pass",
    "rollback_learning_signal":"pass",
    "confidence_clamped_and_adjusted":"pass",
    "deterministic_journal_entry":"pass",
    "failure_requires_evidence":"pass",
    "success_cannot_claim_rollback":"pass",
    "journal_tamper_detected":"pass",
    "false_command_execution_claim_rejected":"pass"
},indent=2))
