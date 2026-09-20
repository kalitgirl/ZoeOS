from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skills.evolution.evolution_journal import EvolutionJournal
from skills.evolution.learning_snapshot import (
    EvolutionLearningSnapshot,
    EvolutionLearningSnapshotError,
)


def run():
    with tempfile.TemporaryDirectory() as td:
        journal_path = Path(td) / "evolution-journal.json"
        journal = EvolutionJournal(journal_path)
        snapshotter = EvolutionLearningSnapshot(journal)

        empty = snapshotter.capture()
        assert empty["record_kind"] == "zoeos_evolution_learning_snapshot"
        assert empty["record_count"] == 0
        assert empty["candidate_confidence"] == {}
        assert empty["advisory_only"] is True
        assert empty["repository_actions_allowed"] is False
        assert empty["source_modification_allowed"] is False
        assert empty["execution_authority_granted"] is False
        assert snapshotter.verify_current(empty).ok is True
        assert snapshotter.capture() == empty

        first = journal.append(
            candidate_id="improve_evolution_planning",
            proposal_fingerprint="a" * 64,
            outcome="success",
            validation_passed=True,
            rollback_performed=False,
            starting_confidence=0.50,
            evidence={"runtime_validation": 749},
        )
        assert first["confidence_after"] == 0.55

        learned = snapshotter.capture()
        assert learned["record_count"] == 1
        assert learned["success_count"] == 1
        assert learned["failure_count"] == 0
        assert learned["candidate_confidence"] == {"improve_evolution_planning": 0.55}
        assert learned["journal_fingerprint"] == journal.status()["journal_fingerprint"]
        assert snapshotter.verify_current(learned).ok is True

        journal.append(
            candidate_id="improve_evolution_planning",
            proposal_fingerprint="b" * 64,
            outcome="failure",
            validation_passed=False,
            rollback_performed=True,
            starting_confidence=0.99,
            evidence={"reason": "regression_caught"},
        )
        updated = snapshotter.capture()
        assert updated["record_count"] == 2
        assert updated["failure_count"] == 1
        assert updated["rollback_count"] == 1
        assert updated["candidate_confidence"]["improve_evolution_planning"] == 0.45
        assert updated["snapshot_fingerprint"] != learned["snapshot_fingerprint"]

        stale = snapshotter.verify_current(learned)
        assert stale.ok is False
        assert "journal_fingerprint_stale" in stale.reasons

        tampered = dict(updated)
        tampered["candidate_confidence"] = {"improve_evolution_planning": 0.99}
        bad = snapshotter.verify_current(tampered)
        assert bad.ok is False
        assert "snapshot_fingerprint_mismatch" in bad.reasons

        raw = json.loads(journal_path.read_text(encoding="utf-8"))
        raw["records"][0]["outcome"] = "failure"
        journal_path.write_text(json.dumps(raw, sort_keys=True), encoding="utf-8")
        blocked = False
        try:
            snapshotter.capture()
        except EvolutionLearningSnapshotError as exc:
            blocked = "journal_verification_failed" in str(exc)
        assert blocked is True

    print(json.dumps({
        "empty_verified_snapshot": "pass",
        "deterministic_snapshot": "pass",
        "verified_success_confidence_exposed": "pass",
        "verified_failure_confidence_exposed": "pass",
        "rollback_count_exposed": "pass",
        "journal_fingerprint_bound": "pass",
        "stale_snapshot_rejected": "pass",
        "snapshot_tamper_rejected": "pass",
        "corrupt_journal_fails_closed": "pass",
        "no_repository_source_or_execution_authority": "pass",
    }, sort_keys=True))


if __name__ == "__main__":
    run()
