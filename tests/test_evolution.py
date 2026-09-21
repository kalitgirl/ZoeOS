"""Behavioral checks for the host evidence boundary and learned proposal ranking."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from skills.evolution.evidence import MAX_JOURNAL_BYTES, WINDOW, execution_snapshot, outcome_snapshot
from skills.evolution.runner import main
from skills.evolution.safe_evolution_proposal_engine import EvolutionProposalError, SafeEvolutionProposalEngine, fingerprint
from skills.evolution.service import EvolutionRunner, PERMISSIONS, chat_payload
from zoeos_integration.cognitive_session import CognitiveTransport, SkillBinding, ZoeCognitiveSession
from zoeos_integration.execution_learning import ExecutionLearningLedger
from zoeos_integration.orchestrator import ZoeOrchestrator
from zoeos_integration.skill_registry import SkillRegistry
from zoeos_integration.verified_outcome_learning import VerifiedOutcomeJournal, make_outcome_evidence

ROOT = Path(__file__).resolve().parents[1]


def candidate(name="candidate_a", benefit=.7):
    return {"candidate_id": name, "title": name, "summary": "A bounded test improvement.",
            "benefit": benefit, "confidence": .8, "reversibility": .9, "testability": 1., "risk": .1,
            "required_tests": ["tests/test_evolution.py"], "rollback_plan": "Revert this change.", "touches_invariants": []}


def outcome(attempt="attempt-a", key="candidate_a", success=True):
    return make_outcome_evidence(
        attempt_id=attempt, candidate_key=key, baseline_commit_sha="a" * 40,
        outcome="success" if success else "failure", validation_status="success" if success else "failure",
        autonomy_decision="allow", rollback_state="available" if success else "applied",
        failure_reasons=[] if success else ["regression failed"], resulting_commit_sha="b" * 40 if success else None,
    )


def receipt(identifier="exec-a", skill="voice", status="failed"):
    ready = status != "blocked"
    return {"execution_id": identifier, "skill_id": skill, "status": status,
            "preflight_ready": ready, "started": ready, "succeeded": status == "succeeded",
            "blockers": ["backend_unavailable"] if status == "blocked" else [],
            "error": "RuntimeError: backend failed" if status == "failed" else None}


def reseal(proposal):
    proposal.pop("evolution_proposal_fingerprint", None)
    proposal["evolution_proposal_fingerprint"] = fingerprint(proposal)
    return proposal


class ProposalTests(unittest.TestCase):
    def propose(self, **kwargs):
        return SafeEvolutionProposalEngine().propose(
            kwargs.pop("observations", []), kwargs.pop("candidates", [candidate(), candidate("candidate_b", .69)]),
            component_version="test", **kwargs,
        )

    def test_manifest_inputs_and_legacy_aliases(self):
        request = {"action": "propose", "observations": [{"outcome": "success"}],
                   "candidates": [candidate()], "component_version": "test"}
        original = main(request)
        aliased = main({"action": "propose", "verified_outcomes": request["observations"],
                        "improvement_candidates": request["candidates"], "component_version": "test"})
        self.assertEqual(original, aliased)
        for key in ("proposal", "proposal_for_verification"):
            self.assertTrue(main({"action": "verify", key: original})["ok"])
        with self.assertRaisesRegex(ValueError, "conflicting_input_alias"):
            main(request | {"verified_outcomes": []})
        manifest = json.loads((ROOT / "skills/evolution/manifest.json").read_text())
        self.assertLessEqual(set(request), set(manifest["inputs"]))

    def test_unverified_alias_does_not_change_learned_ranking(self):
        value = main({"verified_outcomes": [{"outcome": "failure", "candidate_key": "candidate_a"}],
                      "improvement_candidates": [candidate()], "component_version": "test"})
        self.assertEqual(value["selected_candidate"]["learning_adjustment"], 0)
        self.assertFalse(value["context"]["host_evidence_admitted"])

    def test_relevant_failure_changes_selection_and_success_restores_it(self):
        self.assertEqual(self.propose()["selected_candidate"]["candidate_id"], "candidate_a")
        failed = self.propose(learned_outcomes=[outcome(success=False)])
        self.assertEqual(failed["selected_candidate"]["candidate_id"], "candidate_b")
        recovered = self.propose(learned_outcomes=[outcome(success=False), outcome("b"), outcome("c")])
        self.assertEqual(recovered["selected_candidate"]["candidate_id"], "candidate_a")
        self.assertEqual(recovered["selected_candidate"]["learning_adjustment"], .02)
        self.assertTrue(SafeEvolutionProposalEngine.verify(recovered).ok)

    def test_unrelated_evidence_does_not_adjust_candidates(self):
        result = self.propose(learned_outcomes=[outcome(key="unrelated")])
        self.assertTrue(all(row["learning_adjustment"] == 0 for row in result["ranked_candidates"]))

    def test_duplicate_attempt_not_new_learning_and_conflicting_repeat_rejected(self):
        row = outcome()
        once = self.propose(learned_outcomes=[row])
        self.assertEqual(once, self.propose(learned_outcomes=[row, row]))
        with self.assertRaisesRegex(ValueError, "conflicting_development_attempt"):
            self.propose(learned_outcomes=[row, outcome(success=False)])

    def test_adjustment_is_bounded(self):
        for success, limit in ((True, .12), (False, -.2)):
            rows = [outcome(str(i), success=success) for i in range(10)]
            result = self.propose(candidates=[candidate()], learned_outcomes=rows)
            self.assertEqual(result["selected_candidate"]["learning_adjustment"], limit)

    def test_observation_identity_is_bound_and_inputs_are_copied(self):
        obs = [{"outcome": "success", "change": "one"}]
        first = self.propose(observations=obs)
        obs[0]["change"] = "two"
        second = self.propose(observations=obs)
        self.assertNotEqual(first["evolution_proposal_fingerprint"], second["evolution_proposal_fingerprint"])
        self.assertEqual(first["observations"][0]["change"], "one")

    def test_rehashed_changes_to_winner_scores_learning_and_authority_rejected(self):
        original = self.propose(learned_outcomes=[outcome()])
        mutations = [
            lambda p: p["selected_candidate"].update(risk=999),
            lambda p: p["selected_candidate"].update(touches_invariants=["canonical_zoe_identity"]),
            lambda p: p["candidate_inputs"][0].update(touches_invariants=["canonical_zoe_identity"]),
            lambda p: p["ranked_candidates"][0].update(score=900),
            lambda p: p["learning_summary"].update(unique_development_outcomes=100),
            lambda p: p.update(push_performed=True),
        ]
        for mutate in mutations:
            changed = copy.deepcopy(original)
            mutate(changed)
            self.assertFalse(SafeEvolutionProposalEngine.verify(reseal(changed)).ok)

    def test_invalid_inputs_fail_without_execution(self):
        for value in (True, float("nan"), float("inf"), -1, 2, "0.5", None):
            row = candidate()
            row["confidence"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.propose(candidates=[row])
        for field, value in (("required_tests", "looks-like-a-list"), ("required_tests", []),
                             ("rollback_plan", " "), ("touches_invariants", "identity")):
            row = candidate()
            row[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.propose(candidates=[row])
        with self.assertRaisesRegex(ValueError, "duplicate_candidate"):
            self.propose(candidates=[candidate(), candidate()])
        for bad in (None, [], "text", {"schema_version": True}):
            self.assertFalse(SafeEvolutionProposalEngine.verify(bad).ok)

    def test_tampered_development_evidence_rejected(self):
        row = outcome()
        row["candidate_key"] = "different"
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            self.propose(learned_outcomes=[row])


class HostTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / "skills/evolution", self.root / "skills/evolution", ignore=shutil.ignore_patterns("__pycache__"))
        (self.root / "ZOEOS_SYSTEM_MANIFEST.json").write_text('{"version":"test"}')
        self.runner = EvolutionRunner(self.root)
        self.journal = VerifiedOutcomeJournal(self.runner.outcome_path)
        self.ledger = ExecutionLearningLedger(self.runner.execution_path)
        self.catalogue = json.loads((self.root / "skills/evolution/candidates.json").read_text())

    def files(self):
        return {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def test_fresh_runtime_returns_honest_backlog_proposal_and_does_not_write(self):
        before = self.files()
        with patch("subprocess.run", side_effect=AssertionError("no commands")), patch("socket.create_connection", side_effect=AssertionError("no network")):
            result = self.runner.execute()
        self.assertIn("no matching verified", result["message"])
        self.assertTrue(result["verification"]["ok"])
        self.assertEqual(before, self.files())

    def test_runtime_failure_produces_real_investigation_candidate(self):
        self.ledger.append_receipt(receipt())
        result = self.runner.execute()
        self.assertEqual(result["proposal"]["selected_candidate"]["candidate_id"], "diagnose_voice")
        self.assertIn("1 failed", result["message"])
        self.assertEqual(result["evidence"]["execution"]["records_used"], 1)

    def test_blocked_receipt_is_not_mislabeled_as_a_failed_execution(self):
        self.ledger.append_receipt(receipt(status="blocked"))
        result = self.runner.execute()
        self.assertIn("0 failed and 1 blocked", result["message"])
        self.assertEqual(result["proposal"]["learning_summary"]["failed_changes_seen"], 0)
        self.assertEqual(result["proposal"]["learning_summary"]["blocked_executions_seen"], 1)

    def test_development_journal_adjusts_matching_backlog_candidate(self):
        key = self.catalogue[0]["candidate_id"]
        before = self.runner.execute()["proposal"]
        self.journal.append_verified(outcome(key=key, success=False))
        response = self.runner.execute()
        after = response["proposal"]
        self.assertNotEqual(before["selected_candidate"]["candidate_id"], after["selected_candidate"]["candidate_id"])
        original = next(row for row in after["ranked_candidates"] if row["candidate_id"] == key)
        self.assertEqual(original["learning_adjustment"], -.06)
        self.assertEqual(original["learning"]["failures"], 1)
        self.assertIn("baseline_commit_sha", after["learned_outcomes"][0])
        self.assertIn(self.catalogue[0]["title"], response["message"])
        self.assertIn("0 successful, 1 failed", response["message"])

    def test_learning_status_explains_which_candidate_failed(self):
        self.journal.append_verified(outcome(key=self.catalogue[0]["candidate_id"], success=False))
        result = self.runner.execute(chat_payload("What have you learned from recent development?"))
        self.assertEqual(result["action"], "status")
        self.assertIn(self.catalogue[0]["candidate_id"].replace("_", " "), result["message"])
        self.assertIn("ranking adjustment -0.06", result["message"])
        self.assertEqual(result["development_learning"][0]["failures"], 1)

    def test_duplicate_execution_is_ignored_conflict_blocks(self):
        row = receipt()
        self.ledger.append_receipt(row)
        first = self.runner.execute()["proposal"]["selected_candidate"]
        self.ledger.append_receipt(row)
        result = self.runner.execute()
        self.assertEqual(first, result["proposal"]["selected_candidate"])
        self.assertEqual(result["evidence"]["execution"]["duplicate_records_ignored"], 1)
        self.ledger.append_receipt(receipt(status="succeeded"))
        with self.assertRaisesRegex(ValueError, "conflicting_execution_receipt"):
            self.runner.execute()

    def test_duplicate_development_outcome_not_counted_twice(self):
        row = outcome(key=self.catalogue[0]["candidate_id"])
        self.journal.append_verified(row)
        first = self.runner.execute()["proposal"]["selected_candidate"]
        self.journal.append_verified(row)
        result = self.runner.execute()
        self.assertEqual(first, result["proposal"]["selected_candidate"])
        self.assertEqual(result["evidence"]["development"]["duplicate_records_ignored"], 1)

    def test_proposal_receipts_do_not_feed_their_own_learning(self):
        first = self.runner.execute()["proposal"]
        self.ledger.append_receipt(receipt(skill="evolution", status="succeeded"))
        second = self.runner.execute()["proposal"]
        self.assertEqual(first, second)

    def test_corrupt_history_stops_both_status_and_proposals(self):
        self.ledger.append_receipt(receipt())
        self.runner.execution_path.write_text(self.runner.execution_path.read_text().replace('"voice"', '"forge"'))
        for action in ("status", "propose"):
            with self.subTest(action=action), self.assertRaisesRegex(ValueError, "journal_hash"):
                self.runner.execute({"action": action})

    def test_resealed_semantically_invalid_development_record_is_rejected(self):
        self.journal.append_verified(outcome())
        row = json.loads(self.runner.outcome_path.read_text())
        row["autonomy_decision"] = "reject"
        row.pop("record_hash")
        row["record_hash"] = fingerprint(row)
        self.runner.outcome_path.write_text(json.dumps(row) + "\n")
        with self.assertRaisesRegex(ValueError, "autonomy"):
            self.runner.execute()

    def test_duplicate_json_keys_and_oversized_or_symlinked_history_rejected(self):
        self.runner.execution_path.parent.mkdir(parents=True, exist_ok=True)
        self.runner.execution_path.write_text('{"sequence":1,"sequence":2}\n')
        with self.assertRaisesRegex(ValueError, "duplicate_json_key"):
            self.runner.execute()
        self.runner.execution_path.write_bytes(b'x' * (MAX_JOURNAL_BYTES + 1))
        with self.assertRaisesRegex(ValueError, "journal_byte_limit"):
            self.runner.execute()
        if hasattr(os, "O_NOFOLLOW"):
            self.runner.execution_path.unlink()
            self.runner.execution_path.symlink_to(self.root / "ZOEOS_SYSTEM_MANIFEST.json")
            with self.assertRaisesRegex(ValueError, "journal_unreadable"):
                self.runner.execute()

    def test_host_rejects_supplied_paths_outcomes_scores_and_unknown_actions(self):
        for key in ("outcome_path", "observations", "verified_outcomes", "candidates", "permissions"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "only a host action"):
                self.runner.execute({"action": "propose", key: []})
        with self.assertRaises(ValueError):
            self.runner.execute({"action": "execute"})
        with self.assertRaises(ValueError):
            self.runner.execute(chat_payload('/skill evolution {"verified_outcomes":[]}'))

    def test_new_runner_retains_learning_and_source_drift_changes_fingerprint(self):
        self.ledger.append_receipt(receipt())
        first = self.runner.execute()["proposal"]
        self.assertEqual(first, EvolutionRunner(self.root).execute()["proposal"])
        (self.root / "ZOEOS_SYSTEM_MANIFEST.json").write_text('{"version":"changed"}')
        self.assertNotEqual(first["evolution_proposal_fingerprint"], self.runner.execute()["proposal"]["evolution_proposal_fingerprint"])

    def test_history_window_is_reported_and_duplicates_outside_window_detected(self):
        # Build a valid existing-format chain directly to keep this test linear.
        rows = []
        previous = "GENESIS"
        first = self.ledger.append_receipt(receipt())
        for n in range(WINDOW + 2):
            row = dict(first, sequence=n + 1, execution_id=f"event-{n}", previous_hash=previous)
            row.pop("record_hash")
            row["record_hash"] = fingerprint(row)
            rows.append(row)
            previous = row["record_hash"]
        self.runner.execution_path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        records, report = execution_snapshot(self.runner.execution_path)
        self.assertEqual(len(records), WINDOW)
        self.assertEqual(report["records_scanned"], WINDOW + 2)
        self.assertEqual(records[0]["execution_id"], "event-2")
        self.ledger.append_receipt(receipt(identifier="event-0", status="succeeded"))
        with self.assertRaisesRegex(ValueError, "conflicting_execution_receipt"):
            self.runner.execute()

    def test_connected_chat_returns_receipts_and_permission_denial(self):
        registry, _ = SkillRegistry.discover(ROOT / "skills")
        session = ZoeCognitiveSession(registry, ZoeOrchestrator(registry), transport=CognitiveTransport(), bindings={
            "evolution": SkillBinding(self.runner.execute, PERMISSIONS, payload_builder=chat_payload),
        })
        for query in ("What should we improve next?", "Zoe evolution propose", "/skill evolution status", "Review your development progress"):
            turn = session.respond(query)
            self.assertTrue(turn.ok, turn.message)
            self.assertEqual(turn.execution_receipt["status"], "succeeded")
        combined = session.respond("What should we improve next, and what have you learned from recent development?")
        self.assertEqual(combined.execution_receipt["result_summary"]["action"], "propose")
        session.bind("evolution", SkillBinding(self.runner.execute, payload_builder=chat_payload))
        blocked = session.respond("What should we improve next?")
        self.assertFalse(blocked.ok)
        self.assertEqual(blocked.execution_receipt["status"], "blocked")
        self.assertIn("permission_missing:files.read", blocked.message)


if __name__ == "__main__":
    unittest.main()
