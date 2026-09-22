"""Host-only p11 preparation, freshness and compatibility regressions."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from skills.evolution.evolution_journal import EvolutionJournal
from skills.evolution.learning_snapshot import EvolutionLearningSnapshot
from skills.evolution.safe_evolution_proposal_engine import SafeEvolutionProposalEngine
from skills.evolution.service import EvolutionRunner, PERMISSIONS, chat_payload
from skills.evolution.snapshot_bound_proposal import SnapshotBoundProposalPreparer
from zoeos_integration.cognitive_session import CognitiveTransport, SkillBinding, ZoeCognitiveSession
from zoeos_integration.evolution_executor import EvolutionExecutorBridge
from zoeos_integration.orchestrator import ZoeOrchestrator
from zoeos_integration.skill_registry import SkillRegistry
from zoeos_integration.verified_outcome_learning import VerifiedOutcomeJournal, make_outcome_evidence


ROOT = Path(__file__).resolve().parents[1]


def candidate(name="candidate_a", benefit=.7):
    return {"candidate_id": name, "title": name, "summary": "A bounded improvement.",
            "benefit": benefit, "confidence": .8, "reversibility": .9,
            "testability": 1., "risk": .1, "required_tests": ["tests/test_evolution_preparation.py"],
            "rollback_plan": "Revert the isolated change.", "touches_invariants": []}


class HostPreparationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copytree(ROOT / "skills/evolution", self.root / "skills/evolution",
                        ignore=shutil.ignore_patterns("__pycache__"))
        (self.root / "ZOEOS_SYSTEM_MANIFEST.json").write_text('{"version":"test"}')
        self.candidates = [candidate(), candidate("candidate_b", .69)]
        (self.root / "skills/evolution/candidates.json").write_text(json.dumps(self.candidates))
        self.runner = EvolutionRunner(self.root)
        self.journal = EvolutionJournal(self.runner.evolution_path)

    def prepare(self):
        return self.runner.execute({"action": "prepare"})

    def append(self, *, success=False, event="one"):
        return self.journal.append(
            candidate_id="candidate_a", proposal_fingerprint="a" * 64,
            outcome="success" if success else "failure", validation_passed=success,
            rollback_performed=not success, starting_confidence=.8,
            evidence={"fixture_event": event},
        )

    def files(self):
        return {str(path.relative_to(self.root)): path.read_bytes()
                for path in self.root.rglob("*") if path.is_file()}

    def test_empty_history_returns_exact_replayable_p11_proposal(self):
        result = self.prepare()
        self.assertEqual(result["action"], "prepare")
        self.assertEqual(result["proposal"], result["preparation"]["proposal"])
        self.assertTrue(result["preparation_verification"]["ok"])
        self.assertTrue(result["verification"]["ok"])
        self.assertTrue(SnapshotBoundProposalPreparer.verify_current(result["preparation"], self.journal).ok)
        self.assertTrue(SafeEvolutionProposalEngine.verify(result["proposal"]).ok)
        self.assertEqual(result["proposal"]["learned_outcomes"], [])
        context = result["proposal"]["context"]
        self.assertEqual(context["evidence_source"], "host_verified_learning_snapshot")
        self.assertEqual(context["verified_learning_snapshot_fingerprint"],
                         result["preparation"]["learning_snapshot_fingerprint"])
        self.assertEqual(context["verified_learning_journal_fingerprint"],
                         result["preparation"]["journal_fingerprint"])

    def test_prepare_is_read_only_and_has_no_command_or_network_access(self):
        self.append()
        before = self.files()
        with patch("subprocess.run", side_effect=AssertionError("no commands")), \
             patch("socket.create_connection", side_effect=AssertionError("no network")):
            result = self.prepare()
        self.assertEqual(before, self.files())
        preparation = result["preparation"]
        self.assertIs(preparation["advisory_only"], True)
        for field in ("source_modification_allowed", "repository_actions_allowed",
                      "execution_authority_granted", "memory_persistence_allowed"):
            self.assertIs(preparation[field], False)
        for field in ("repository_action_performed", "code_modified", "branch_created",
                      "push_performed", "merge_performed", "promotion_performed"):
            self.assertIs(result["proposal"][field], False)

    def test_missing_runtime_stays_missing(self):
        self.assertFalse((self.root / ".zoeos_runtime").exists())
        before = self.files()
        self.prepare()
        self.assertFalse((self.root / ".zoeos_runtime").exists())
        self.assertEqual(before, self.files())

    def test_failed_ci_sync_is_disclosed_without_discarding_verified_local_history(self):
        self.append()
        class FailedSync:
            def status(self):
                return {"state": "error"}
        self.runner.ci_sync = FailedSync()
        result = self.prepare()
        self.assertTrue(result["preparation_verification"]["ok"])
        self.assertIn("last CI sync failed", result["message"])
        self.assertIn("previously verified local history", result["message"])

    def test_metadata_confidence_affects_prepare_but_not_legacy_propose(self):
        legacy_before = self.runner.execute()["proposal"]
        self.append()
        result = self.prepare()
        preparation = result["preparation"]
        row = next(row for row in result["proposal"]["ranked_candidates"]
                   if row["candidate_id"] == "candidate_a")
        self.assertEqual(row["confidence"], .7)
        self.assertEqual(row["learning_adjustment"], 0)
        self.assertEqual(row["learning"]["failures"], 0)
        self.assertEqual(result["proposal"]["selected_candidate"]["candidate_id"], "candidate_b")
        self.assertEqual(preparation["learning_bindings"]["candidate_a"],
                         {"input_confidence": .8, "verified_snapshot_confidence": .7})
        self.assertEqual(result["evidence"]["ci"]["metadata_only_records"], 1)
        legacy_after = self.runner.execute()["proposal"]
        self.assertEqual(legacy_before["ranked_candidates"], legacy_after["ranked_candidates"])
        self.assertEqual(legacy_after["learned_outcomes"], [])

    def test_legacy_development_failure_is_not_reinterpreted_as_snapshot_learning(self):
        evidence = make_outcome_evidence(
            attempt_id="development-failure", candidate_key="candidate_a", baseline_commit_sha="a" * 40,
            outcome="failure", validation_status="failure", autonomy_decision="allow",
            rollback_state="applied", failure_reasons=["regression failed"], resulting_commit_sha=None,
        )
        VerifiedOutcomeJournal(self.runner.outcome_path).append_verified(evidence)
        prepared = self.prepare()["proposal"]
        legacy = self.runner.execute()["proposal"]
        self.assertEqual(prepared["learned_outcomes"], [])
        self.assertEqual(prepared["selected_candidate"]["candidate_id"], "candidate_a")
        self.assertEqual(legacy["selected_candidate"]["candidate_id"], "candidate_b")
        failed = next(row for row in legacy["ranked_candidates"] if row["candidate_id"] == "candidate_a")
        self.assertEqual(failed["learning_adjustment"], -.06)
        self.assertEqual(failed["learning"]["failures"], 1)
        self.assertEqual(self.runner.execute({"action": "status"})["development_learning"][0]["failures"], 1)

    def test_corrupt_journal_blocks_without_repair_or_fallback(self):
        self.append()
        self.journal.path.write_text('{"corrupt":true}')
        before = self.files()
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertEqual(before, self.files())

    def test_journal_drift_between_host_evidence_and_snapshot_capture_blocks(self):
        original = EvolutionLearningSnapshot.capture

        def capture_after_change(snapshot):
            self.append(event="before-capture")
            return original(snapshot)

        with patch.object(EvolutionLearningSnapshot, "capture", capture_after_change), self.assertRaises(ValueError):
            self.prepare()

    def test_journal_drift_after_snapshot_capture_blocks(self):
        original = EvolutionLearningSnapshot.capture

        def capture_then_change(snapshot):
            result = original(snapshot)
            self.append(event="after-capture")
            return result

        with patch.object(EvolutionLearningSnapshot, "capture", capture_then_change), self.assertRaises(ValueError):
            self.prepare()

    def test_journal_drift_after_preparer_before_return_blocks(self):
        original = SnapshotBoundProposalPreparer.prepare

        def prepare_then_change(preparer, **kwargs):
            result = original(preparer, **kwargs)
            self.append(event="after-prepare")
            return result

        with patch.object(SnapshotBoundProposalPreparer, "prepare", prepare_then_change), self.assertRaises(ValueError):
            self.prepare()

    def test_source_drift_during_preparation_blocks(self):
        original = SnapshotBoundProposalPreparer.prepare

        def prepare_then_change_source(preparer, **kwargs):
            result = original(preparer, **kwargs)
            catalogue = self.root / "skills/evolution/candidates.json"
            catalogue.write_text(json.dumps([candidate("candidate_changed")]))
            return result

        with patch.object(SnapshotBoundProposalPreparer, "prepare", prepare_then_change_source):
            with self.assertRaisesRegex(ValueError, "source changed"):
                self.prepare()

    def test_rehashed_snapshot_confidence_cannot_replace_journal_truth(self):
        original = EvolutionLearningSnapshot.capture

        def forged_capture(snapshot):
            result = original(snapshot)
            result["candidate_confidence"] = {"candidate_a": 0.}
            from skills.evolution.safe_evolution_proposal_engine import fingerprint
            result["snapshot_fingerprint"] = fingerprint(
                {key: value for key, value in result.items() if key != "snapshot_fingerprint"})
            return result

        with patch.object(EvolutionLearningSnapshot, "capture", forged_capture), self.assertRaises(ValueError):
            self.prepare()

    def test_rehashed_preparation_binding_tamper_rejected_before_return(self):
        self.append()
        original = SnapshotBoundProposalPreparer.prepare

        def prepare_then_forge(preparer, **kwargs):
            result = copy.deepcopy(original(preparer, **kwargs))
            result["learning_bindings"]["candidate_a"]["verified_snapshot_confidence"] = 1.
            from skills.evolution.safe_evolution_proposal_engine import fingerprint
            result["preparation_fingerprint"] = fingerprint(
                {key: value for key, value in result.items() if key != "preparation_fingerprint"})
            return result

        with patch.object(SnapshotBoundProposalPreparer, "prepare", prepare_then_forge), self.assertRaises(ValueError):
            self.prepare()

    def test_chat_cannot_supply_snapshot_paths_candidates_or_permissions(self):
        for key, value in (("snapshot", {}), ("journal_path", "/tmp/forged.json"),
                           ("candidates", self.candidates), ("observations", []),
                           ("learned_outcomes", []), ("permissions", ["files.write"]),
                           ("context", {}), ("preparation", {})):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.runner.execute({"action": "prepare", key: value})
        with self.assertRaises(ValueError):
            self.runner.execute(chat_payload('/skill evolution prepare {"snapshot":{}}'))

    def test_explicit_and_natural_chat_requests_route_with_permission_gate(self):
        registry, _ = SkillRegistry.discover(ROOT / "skills")
        session = ZoeCognitiveSession(registry, ZoeOrchestrator(registry), transport=CognitiveTransport(), bindings={
            "evolution": SkillBinding(self.runner.execute, PERMISSIONS, payload_builder=chat_payload),
        })
        for message in ("/skill evolution prepare", "Zoe evolution prepare", "Prepare my next Evolution step"):
            with self.subTest(message=message):
                self.assertEqual(chat_payload(message), {"action": "prepare"})
                turn = session.respond(message)
                self.assertTrue(turn.ok, turn.message)
                self.assertEqual(turn.execution_receipt["status"], "succeeded")
                self.assertEqual(turn.execution_receipt["result_summary"]["action"], "prepare")
        session.bind("evolution", SkillBinding(self.runner.execute, payload_builder=chat_payload))
        denied = session.respond("Prepare my next Evolution step")
        self.assertFalse(denied.ok)
        self.assertEqual(denied.execution_receipt["status"], "blocked")
        self.assertIn("permission_missing:files.read", denied.message)

    def test_preparation_and_nested_proposal_do_not_enter_existing_executor(self):
        result = self.prepare()
        bridge = EvolutionExecutorBridge(self.root)
        with patch.object(bridge, "_git", side_effect=AssertionError("no Git inspection")):
            with self.assertRaisesRegex(ValueError, "evolution_replayable_proposal_required"):
                bridge.prepare(result["preparation"], "kalitgirl/ZoeOS")
            with self.assertRaisesRegex(ValueError, "evolution_proposal_source_changed"):
                bridge.prepare(result["proposal"], "kalitgirl/ZoeOS")

    def test_preparation_dependencies_are_in_source_snapshot(self):
        files = self.prepare()["proposal"]["context"]["source_snapshot"]["files"]
        for path in ("skills/evolution/learning_snapshot.py", "skills/evolution/snapshot_bound_proposal.py",
                     "skills/evolution/host_preparation.py"):
            self.assertIn(path, files)
            self.assertIn("sha256", files[path])


if __name__ == "__main__":
    unittest.main()
