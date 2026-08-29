import json
from pathlib import Path
from tempfile import TemporaryDirectory

from zoeos_integration.verified_outcome_learning import (
    VerifiedOutcomeError,
    VerifiedOutcomeJournal,
    VerifiedOutcomeJournalIntegrityError,
    make_outcome_evidence,
    validate_outcome_evidence,
)

BASELINE = "932d22d1c4f02ac06c369574fab741f23563be84"
RESULT = "a" * 40

success_a = make_outcome_evidence(
    attempt_id="attempt-001",
    candidate_key="verified-outcome-learning",
    baseline_commit_sha=BASELINE,
    outcome="success",
    validation_status="success",
    autonomy_decision="allow",
    rollback_state="available",
    resulting_commit_sha=RESULT,
)
success_b = make_outcome_evidence(
    attempt_id="attempt-001",
    candidate_key="verified-outcome-learning",
    baseline_commit_sha=BASELINE,
    outcome="success",
    validation_status="success",
    autonomy_decision="allow",
    rollback_state="available",
    resulting_commit_sha=RESULT,
)
assert success_a == success_b
assert validate_outcome_evidence(success_a) == success_a["fingerprint_sha256"]

failure = make_outcome_evidence(
    attempt_id="attempt-002",
    candidate_key="verified-outcome-learning",
    baseline_commit_sha=BASELINE,
    outcome="failure",
    validation_status="failure",
    autonomy_decision="allow",
    rollback_state="applied",
    failure_reasons=["smoke_test_failure", "smoke_test_failure", "compile_failure"],
)
assert failure["failure_reasons"] == ["compile_failure", "smoke_test_failure"]

with TemporaryDirectory() as tmp:
    path = Path(tmp) / "verified-outcomes.jsonl"
    journal = VerifiedOutcomeJournal(path)
    first = journal.append_verified(success_a)
    second = journal.append_verified(failure)
    verification = journal.verify_integrity()
    assert verification.ok is True
    assert verification.record_count == 2
    assert first["previous_hash"] == "GENESIS"
    assert second["previous_hash"] == first["record_hash"]

    signals = journal.learning_signals()
    assert signals == [{
        "kind": "verified_development_outcome",
        "candidate_key": "verified-outcome-learning",
        "successes": 1,
        "failures": 1,
        "net_score": 0,
        "failure_reasons": [
            {"reason": "compile_failure", "count": 1},
            {"reason": "smoke_test_failure", "count": 1},
        ],
        "advisory_only": True,
    }]

    tampered_journal = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    tampered_journal["outcome"] = "failure"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[0] = json.dumps(tampered_journal, sort_keys=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert journal.verify_integrity().ok is False
    try:
        journal.learning_signals()
        raise AssertionError("corrupt journal must block learning")
    except VerifiedOutcomeJournalIntegrityError:
        pass

tampered = dict(success_a)
tampered["candidate_key"] = "forged-candidate"
try:
    validate_outcome_evidence(tampered)
    raise AssertionError("tampered evidence must be rejected")
except VerifiedOutcomeError as exc:
    assert "fingerprint_mismatch" in str(exc)

try:
    make_outcome_evidence(
        attempt_id="attempt-003",
        candidate_key="invalid-success",
        baseline_commit_sha=BASELINE,
        outcome="success",
        validation_status="failure",
        autonomy_decision="allow",
        rollback_state="available",
    )
    raise AssertionError("success without successful validation must fail")
except VerifiedOutcomeError as exc:
    assert "successful_validation" in str(exc)

try:
    make_outcome_evidence(
        attempt_id="attempt-004",
        candidate_key="invalid-success",
        baseline_commit_sha=BASELINE,
        outcome="success",
        validation_status="success",
        autonomy_decision="reject",
        rollback_state="available",
    )
    raise AssertionError("success with rejected autonomy policy must fail")
except VerifiedOutcomeError as exc:
    assert "autonomy_allow" in str(exc)

with TemporaryDirectory() as tmp:
    journal = VerifiedOutcomeJournal(Path(tmp) / "authority.jsonl")
    record = journal.append_verified(success_a)
    authority = record["authority"]
    assert authority["mode"] == "advisory_learning_only"
    assert authority["may_execute_commands"] is False
    assert authority["may_edit_files"] is False
    assert authority["may_stage_or_push"] is False
    assert authority["may_merge"] is False
    assert authority["may_promote"] is False

print(json.dumps({
    "v0147_verified_outcome_evidence_deterministic": "pass",
    "v0147_success_and_failure_outcomes_hash_chained": "pass",
    "v0147_tampered_evidence_rejected": "pass",
    "v0147_corrupt_journal_blocks_learning": "pass",
    "v0147_verified_failures_influence_learning": "pass",
    "v0147_success_requires_validation_and_autonomy_allow": "pass",
    "v0147_outcome_learning_has_no_execution_authority": "pass"
}, indent=2))
