from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skills.evolution.evolution_journal import EvolutionJournal
from skills.evolution.learning_snapshot import EvolutionLearningSnapshot
from skills.evolution.safe_evolution_proposal_engine import SafeEvolutionProposalEngine
from skills.evolution.snapshot_bound_proposal import (
    SnapshotBoundProposalError,
    SnapshotBoundProposalPreparer,
)


def candidate(candidate_id: str, confidence: float) -> dict:
    return {
        "candidate_id": candidate_id,
        "title": candidate_id,
        "summary": "One bounded Evolution improvement.",
        "benefit": 0.70,
        "confidence": confidence,
        "reversibility": 0.90,
        "testability": 1.0,
        "risk": 0.10,
        "required_tests": ["tests/smoke_test_v0940p11_snapshot_bound_proposal.py"],
        "rollback_plan": "Revert this additive preparation component.",
        "touches_invariants": [],
    }


def run() -> None:
    with tempfile.TemporaryDirectory() as td:
        journal = EvolutionJournal(Path(td) / "evolution-journal.json")
        snapshotter = EvolutionLearningSnapshot(journal)
        preparer = SnapshotBoundProposalPreparer()
        candidates = [candidate("candidate_a", 0.90), candidate("candidate_b", 0.86)]

        baseline = SafeEvolutionProposalEngine().propose(
            [], candidates, component_version="test", learned_outcomes=[], context={}
        )
        assert baseline["selected_candidate"]["candidate_id"] == "candidate_a"

        journal.append(
            candidate_id="candidate_a",
            proposal_fingerprint="a" * 64,
            outcome="failure",
            validation_passed=False,
            rollback_performed=True,
            starting_confidence=0.90,
            evidence={"source": "p11_red_green"},
        )
        snapshot = snapshotter.capture()
        assert snapshot["candidate_confidence"] == {"candidate_a": 0.80}

        first = preparer.prepare(
            journal=journal,
            snapshot=snapshot,
            observations=[],
            candidates=candidates,
            component_version="0.4.0-test",
            context={"purpose": "safe_next_step"},
        )
        second = preparer.prepare(
            journal=journal,
            snapshot=copy.deepcopy(snapshot),
            observations=[],
            candidates=copy.deepcopy(candidates),
            component_version="0.4.0-test",
            context={"purpose": "safe_next_step"},
        )
        assert first == second
        assert first["record_kind"] == "zoeos_snapshot_bound_evolution_proposal_preparation"
        assert first["proposal"]["selected_candidate"]["candidate_id"] == "candidate_b"
        assert first["proposal"]["learned_outcomes"] == []
        bound_a = next(row for row in first["proposal"]["candidate_inputs"] if row["candidate_id"] == "candidate_a")
        assert bound_a["confidence"] == 0.80
        assert first["learning_bindings"]["candidate_a"] == {
            "input_confidence": 0.90,
            "verified_snapshot_confidence": 0.80,
        }
        assert first["learning_snapshot_fingerprint"] == snapshot["snapshot_fingerprint"]
        assert first["journal_fingerprint"] == snapshot["journal_fingerprint"]
        assert first["proposal"]["context"]["verified_learning_snapshot_fingerprint"] == snapshot["snapshot_fingerprint"]
        assert first["proposal"]["context"]["verified_learning_journal_fingerprint"] == snapshot["journal_fingerprint"]
        assert first["advisory_only"] is True
        assert first["source_modification_allowed"] is False
        assert first["repository_actions_allowed"] is False
        assert first["execution_authority_granted"] is False
        assert first["memory_persistence_allowed"] is False
        assert preparer.verify(first).ok is True
        assert preparer.verify_current(first, journal).ok is True

        tampered = copy.deepcopy(first)
        tampered["proposal"]["selected_candidate"]["candidate_id"] = "candidate_a"
        assert preparer.verify(tampered).ok is False

        snapshot_tampered = copy.deepcopy(snapshot)
        snapshot_tampered["candidate_confidence"]["candidate_a"] = 0.99
        try:
            preparer.prepare(
                journal=journal,
                snapshot=snapshot_tampered,
                observations=[],
                candidates=candidates,
                component_version="0.4.0-test",
            )
        except SnapshotBoundProposalError as exc:
            assert "learning_snapshot_not_current" in str(exc)
        else:
            raise AssertionError("tampered snapshot was accepted")

        journal.append(
            candidate_id="candidate_a",
            proposal_fingerprint="b" * 64,
            outcome="success",
            validation_passed=True,
            rollback_performed=False,
            starting_confidence=0.80,
            evidence={"source": "p11_freshness"},
        )
        assert preparer.verify(first).ok is True
        current = preparer.verify_current(first, journal)
        assert current.ok is False
        assert "journal_fingerprint_stale" in current.reasons
        try:
            preparer.prepare(
                journal=journal,
                snapshot=snapshot,
                observations=[],
                candidates=candidates,
                component_version="0.4.0-test",
            )
        except SnapshotBoundProposalError as exc:
            assert "learning_snapshot_not_current" in str(exc)
        else:
            raise AssertionError("stale snapshot was accepted")

    print(json.dumps({
        "fresh_verified_snapshot_prepares": "pass",
        "snapshot_confidence_changes_ranking": "pass",
        "raw_learning_outcomes_not_retrusted": "pass",
        "deterministic_preparation": "pass",
        "snapshot_and_journal_fingerprints_bound": "pass",
        "preparation_tamper_detected": "pass",
        "snapshot_tamper_rejected": "pass",
        "stale_snapshot_rejected": "pass",
        "current_verification_required": "pass",
        "no_edit_git_execution_or_memory_authority": "pass",
    }, sort_keys=True))


if __name__ == "__main__":
    run()
