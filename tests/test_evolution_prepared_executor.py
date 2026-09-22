"""Prepared Evolution provenance through real local execution and CI tracking.

The model and GitHub responses are fixtures; Git, the executor, journal,
approval checks and durable handoff validation are the production components.
"""
from copy import deepcopy
import json
from pathlib import Path
import select
import subprocess
import sys
from threading import Event, Thread
import time
import unittest
from unittest.mock import patch

import test_evolution_executor as fixtures
from skills.evolution import ci_learning as ci
from skills.evolution.evolution_journal import EvolutionJournal
from skills.evolution.learning_snapshot import EvolutionLearningSnapshot
from skills.evolution.runtime_store import write_lock
from skills.evolution.safe_evolution_proposal_engine import fingerprint
from skills.evolution.service import EvolutionRunner
from skills.evolution.snapshot_bound_proposal import SnapshotBoundProposalPreparer
from zoeos_integration import evolution_executor as bridge
from zoeos_integration.project_state_snapshot import ProjectStateSnapshot
from zoeos_integration.zoecode_host import ZoeCodeHost, ZoeCodeHostError


REQUIREMENT = "Compile fixture source"
BINDINGS = {REQUIREMENT: ["python_compile"]}


class PreparedExecutorTests(unittest.TestCase):
    # Reuse setup helpers without importing/subclassing the legacy TestCase,
    # which would otherwise collect all of its tests for a second time.
    git = fixtures.ExecutorRegistrationTests.git
    commit = fixtures.ExecutorRegistrationTests.commit
    register = fixtures.ExecutorRegistrationTests.register

    def setUp(self):
        fixtures.ExecutorRegistrationTests.setUp(self)
        self.candidates = [{
            "candidate_id": "prepared_fixture", "title": "Improve fixture greeting",
            "summary": "Update the isolated greeting source.", "benefit": .7,
            "confidence": .8, "reversibility": 1., "testability": 1., "risk": .1,
            "required_tests": [REQUIREMENT], "rollback_plan": "Revert the greeting change.",
            "touches_invariants": [],
        }]
        (self.root / "skills/evolution/candidates.json").write_text(json.dumps(self.candidates))
        self.base = self.commit()
        self.runner = EvolutionRunner(self.root)
        self.journal = EvolutionJournal(self.runner.evolution_path)
        self.preparation = self.runner.execute({"action": "prepare"})["preparation"]
        self.host = ZoeCodeHost(self.root, model=self.model, required_test_bindings=BINDINGS)

    def preview(self, preparation=None):
        return self.host.preview_prepared_evolution(
            self.preparation if preparation is None else preparation,
            repository=fixtures.REPO, declared_paths=["app.py"],
        )

    def apply(self):
        preview = self.preview()
        result = self.host.apply(preview["request_id"], confirmed=True)
        self.assertTrue(result["ok"] and result["applied"], result)
        self.assertEqual(result["evolution_registration"]["state"], "awaiting_candidate_commit", result)
        return preview["request_id"]

    def append(self, event="changed"):
        return self.journal.append(
            candidate_id="prepared_fixture", proposal_fingerprint="a" * 64,
            outcome="success", validation_passed=True, rollback_performed=False,
            starting_confidence=.8, evidence={"fixture_event": event},
        )

    def assert_unapplied(self):
        self.assertIn('"old"', (self.root / "app.py").read_text())
        self.assertFalse((self.root / bridge.HANDOFF_PATH).exists())
        self.assertFalse(self.host.ledger.path.exists())
        self.assertFalse((self.root / ci.TRACKING_PATH).exists())

    def replay_with_context(self, context, candidates=None):
        # A fully replayable p11 envelope is still not a host-issued preparation.
        for key in ("verified_learning_snapshot_fingerprint", "verified_learning_journal_fingerprint"):
            context.pop(key, None)
        return SnapshotBoundProposalPreparer().prepare(
            journal=self.journal, snapshot=EvolutionLearningSnapshot(self.journal).capture(),
            observations=self.preparation["proposal"]["observations"],
            candidates=self.candidates if candidates is None else candidates,
            component_version=self.preparation["proposal"]["component_version"], context=context,
        )

    def test_preview_retains_full_preparation_without_edit_execution_or_learning(self):
        before = (self.root / "app.py").read_bytes()
        with patch.object(self.host.executor, "apply", side_effect=AssertionError("preview executed")), \
             patch.object(self.journal, "append", side_effect=AssertionError("preview learned")):
            preview = self.preview()
        binding = preview["evolution_binding"]
        self.assertEqual(binding["schema"], "zoeos.evolution-prepared-executor-binding.v1")
        self.assertEqual(binding["preparation"], self.preparation)
        self.assertEqual(binding["proposal"], self.preparation["proposal"])
        self.assertEqual(binding["required_test_bindings"], BINDINGS)
        self.assertEqual(binding["baseline_commit_sha"], self.base)
        self.assertEqual(len(binding["test_registry_fingerprint"]), 64)
        self.assertEqual((self.root / "app.py").read_bytes(), before)
        self.assertFalse(self.journal.path.exists())
        self.assertTrue(all(test["execution_performed"] is False for test in preview["test_preview"]))
        self.assert_unapplied()

    def test_approved_apply_commit_restart_registration_and_exact_ci_learning(self):
        request_id = self.apply()
        head = self.commit()
        self.host = ZoeCodeHost(self.root, model=self.model, required_test_bindings=BINDINGS)
        target = self.register(request_id, head)
        self.assertEqual(target["baseline_commit_sha"], self.base)
        self.assertEqual(target["candidate_head_sha"], head)
        self.assertEqual(target["proposal_fingerprint"], self.preparation["proposal"]["evolution_proposal_fingerprint"])
        self.assertEqual(self.register(request_id, head), target)
        sync = ci.CILearningSync(self.root, client=fixtures.FixtureGitHub([
            fixtures.api_run(head=head, base=self.base),
        ]))
        self.assertEqual(sync.sync_once()["imported"], 1)
        self.assertEqual(sync.sync_once()["imported"], 0)
        self.assertEqual(self.host.ledger.verify()["record_count"], 1)
        stored = (self.root / bridge.HANDOFF_PATH).read_text()
        self.assertNotIn(self.model.content, stored)
        for forbidden in ('"signature"', '"nonce"', '"output"'):
            self.assertNotIn(forbidden, stored)

    def test_preview_copy_cannot_mutate_retained_preparation_or_edits(self):
        preview = self.preview()
        preview["evolution_binding"]["preparation"]["preparation_fingerprint"] = "0" * 64
        preview["evolution_binding"]["repository"] = "other/repo"
        preview["proposed_edits"][0]["content"] = "not the retained edit"
        self.preparation["proposal"]["selected_candidate"]["rollback_plan"] = "forged"
        result = self.host.apply(preview["request_id"], confirmed=True)
        self.assertEqual(result["evolution_registration"]["state"], "awaiting_candidate_commit")
        self.assertEqual((self.root / "app.py").read_text(), self.model.content)

    def test_changed_preparation_or_rehashed_candidate_rollback_and_tests_block(self):
        for field, value in (("confidence", .1), ("rollback_plan", "Forged rollback"),
                             ("required_tests", ["Forged tests"])):
            for rehash in (False, True):
                with self.subTest(field=field, rehash=rehash):
                    altered = deepcopy(self.preparation)
                    altered["proposal"]["selected_candidate"][field] = value
                    if rehash:
                        proposal = altered["proposal"]
                        proposal["evolution_proposal_fingerprint"] = fingerprint({
                            k: v for k, v in proposal.items() if k != "evolution_proposal_fingerprint"})
                        altered["preparation_fingerprint"] = fingerprint({
                            k: v for k, v in altered.items() if k != "preparation_fingerprint"})
                    with patch.object(self.host.coordinator, "preview", side_effect=AssertionError("model called")), \
                         self.assertRaises(ValueError):
                        self.preview(altered)
        self.assert_unapplied()

    def test_detached_proposal_and_legacy_entry_cannot_replace_full_preparation(self):
        with self.assertRaises(ValueError):
            self.preview(self.preparation["proposal"])
        with self.assertRaisesRegex(ValueError, "proposal_source_changed"):
            self.host.preview_evolution(self.preparation["proposal"], repository=fixtures.REPO, declared_paths=["app.py"])
        legacy = self.runner.execute()["proposal"]
        with self.assertRaises(ValueError):
            self.preview(legacy)
        self.assert_unapplied()

    def test_replayable_subset_source_scope_is_rejected(self):
        context = deepcopy(self.preparation["proposal"]["context"])
        context["source_snapshot"] = ProjectStateSnapshot(self.root).capture(["skills/evolution/candidates.json"])
        forged = self.replay_with_context(context)
        self.assertTrue(SnapshotBoundProposalPreparer.verify_current(forged, self.journal).ok)
        with self.assertRaises(ValueError):
            self.preview(forged)
        self.assert_unapplied()

    def test_replayable_untrusted_evidence_source_is_rejected(self):
        context = deepcopy(self.preparation["proposal"]["context"])
        context["evidence_source"] = "host_journal_snapshots"
        forged = self.replay_with_context(context)
        self.assertTrue(SnapshotBoundProposalPreparer.verify_current(forged, self.journal).ok)
        with self.assertRaises(ValueError):
            self.preview(forged)

    def test_replayable_altered_candidates_do_not_replace_host_catalogue(self):
        for field, value in (("confidence", .1), ("rollback_plan", "Invented rollback"),
                             ("summary", "Invented implementation intent")):
            with self.subTest(field=field):
                candidates = deepcopy(self.candidates)
                candidates[0][field] = value
                forged = self.replay_with_context(deepcopy(self.preparation["proposal"]["context"]), candidates)
                self.assertTrue(SnapshotBoundProposalPreparer.verify_current(forged, self.journal).ok)
                with self.assertRaises(ValueError):
                    self.preview(forged)
        self.assert_unapplied()

    def test_replayable_changed_ci_context_cannot_replace_host_evidence(self):
        context = deepcopy(self.preparation["proposal"]["context"])
        context["ci_evidence"]["metadata_only_records"] = 99
        forged = self.replay_with_context(context)
        self.assertTrue(SnapshotBoundProposalPreparer.verify_current(forged, self.journal).ok)
        with self.assertRaises(ValueError):
            self.preview(forged)
        self.assert_unapplied()

    def test_alternate_valid_journal_cannot_replace_host_journal(self):
        other = EvolutionJournal(self.root / ".zoeos_runtime/alternate.json")
        other.append(candidate_id="prepared_fixture", proposal_fingerprint="a" * 64,
                     outcome="success", validation_passed=True, rollback_performed=False,
                     starting_confidence=.8, evidence={"fixture_event": "alternate"})
        snapshot = EvolutionLearningSnapshot(other).capture()
        context = deepcopy(self.preparation["proposal"]["context"])
        for key in ("verified_learning_snapshot_fingerprint", "verified_learning_journal_fingerprint"):
            context.pop(key, None)
        context["ci_evidence"]["journal_fingerprint"] = snapshot["journal_fingerprint"]
        forged = SnapshotBoundProposalPreparer().prepare(
            journal=other, snapshot=snapshot, observations=self.preparation["proposal"]["observations"],
            candidates=self.candidates, component_version=self.preparation["proposal"]["component_version"],
            context=context,
        )
        self.assertTrue(SnapshotBoundProposalPreparer.verify_current(forged, other).ok)
        with self.assertRaises(ValueError):
            self.preview(forged)
        self.assertFalse(self.journal.path.exists())
        self.assert_unapplied()

    def test_host_journal_drift_blocks_before_model(self):
        self.append()
        with patch.object(self.host.coordinator, "preview", side_effect=AssertionError("model called")), \
             self.assertRaises(ValueError):
            self.preview()
        self.assert_unapplied()

    def test_journal_drift_during_model_blocks_before_retention(self):
        original = self.model.generate
        def generate(stage, payload, schema):
            if stage == "prompt_to_spec":
                self.append()
            return original(stage, payload, schema)
        # Coordinator captures the model callback when constructed.
        with patch.object(self.model, "generate", side_effect=generate):
            self.host = ZoeCodeHost(self.root, model=self.model, required_test_bindings=BINDINGS)
            with self.assertRaises(ValueError):
                self.preview()
        self.assertEqual(self.host.store.count(), 0)
        self.assert_unapplied()

    def test_source_drift_during_model_blocks_before_retention(self):
        original = self.model.generate
        def generate(stage, payload, schema):
            result = original(stage, payload, schema)
            if stage == "prompt_to_spec":
                path = self.root / "skills/evolution/candidates.json"
                path.write_text(path.read_text() + "\n")
            return result
        with patch.object(self.model, "generate", side_effect=generate):
            self.host = ZoeCodeHost(self.root, model=self.model, required_test_bindings=BINDINGS)
            with self.assertRaises(ValueError):
                self.preview()
        self.assertEqual(self.host.store.count(), 0)
        self.assert_unapplied()

    def test_journal_drift_after_preview_blocks_before_approval(self):
        preview = self.preview()
        self.append()
        with patch.object(self.host.executor, "issue_approval", side_effect=AssertionError("approval issued")), \
             self.assertRaises(ValueError):
            self.host.apply(preview["request_id"], confirmed=True)
        self.assert_unapplied()

    def test_owner_rejection_expiry_and_replay(self):
        preview = self.preview()
        with self.assertRaisesRegex(ZoeCodeHostError, "explicit_confirmation"):
            self.host.apply(preview["request_id"], confirmed=False)
        self.assert_unapplied()
        self.host.store._clock = lambda: preview["host_apply"]["expires_at"] + 1
        with self.assertRaisesRegex(ValueError, "proposal_not_found_or_expired"):
            self.host.apply(preview["request_id"], confirmed=True)
        self.host = ZoeCodeHost(self.root, model=self.model, required_test_bindings=BINDINGS)
        request_id = self.apply()
        with self.assertRaisesRegex(ValueError, "proposal_not_found_or_expired"):
            self.host.apply(request_id, confirmed=True)
        self.assertEqual(self.host.ledger.verify()["record_count"], 1)

    def test_missing_or_unknown_host_test_mapping_blocks_before_model(self):
        for mapping in ({}, {REQUIREMENT: []}, {REQUIREMENT: ["invented_test"]}):
            with self.subTest(mapping=mapping), self.assertRaises(ValueError):
                host = ZoeCodeHost(self.root, model=self.model, required_test_bindings=mapping)
                with patch.object(host.coordinator, "preview", side_effect=AssertionError("model called")):
                    host.preview_prepared_evolution(self.preparation, repository=fixtures.REPO, declared_paths=["app.py"])
        self.assert_unapplied()

    def test_model_omission_of_required_executable_test_blocks_preview(self):
        self.model.test_ids = []
        with self.assertRaises(ValueError):
            self.preview()
        self.assert_unapplied()

    def test_required_test_mapping_is_host_owned_and_copied(self):
        mapping = deepcopy(BINDINGS)
        self.host = ZoeCodeHost(self.root, model=self.model, required_test_bindings=mapping)
        mapping[REQUIREMENT] = ["invented_test"]
        self.assertEqual(self.preview()["evolution_binding"]["required_test_bindings"], BINDINGS)

    def test_registry_drift_after_preview_blocks_before_execution(self):
        preview = self.preview()
        path = self.root / "modules/ZoeCode/v1.0.0/TRUSTED_EXECUTION_TEST_REGISTRY.json"
        path.write_text(path.read_text() + "\n")
        with self.assertRaisesRegex(ZoeCodeHostError, "coding_runtime_changed"):
            self.host.apply(preview["request_id"], confirmed=True)
        self.assert_unapplied()

    def test_repository_baseline_and_dirty_workspace_still_gate_prepared_path(self):
        with self.assertRaisesRegex(ValueError, "repository_identity_mismatch"):
            self.host.preview_prepared_evolution(self.preparation, repository="other/repo", declared_paths=["app.py"])
        preview = self.preview()
        self.git("commit", "--allow-empty", "-qm", "Moved")
        with self.assertRaisesRegex(ValueError, "baseline_changed"):
            self.host.apply(preview["request_id"], confirmed=True)
        self.assert_unapplied()

    def test_failed_validation_never_registers_success(self):
        self.model.content = "def broken(:\n"
        preview = self.preview()
        result = self.host.apply(preview["request_id"], confirmed=True)
        self.assertFalse(result["ok"])
        self.assertEqual(result["evolution_registration"]["state"], "not_applied")
        with self.assertRaisesRegex(ValueError, "applied_handoff_required"):
            self.register(preview["request_id"], self.base)
        self.assertIn('"old"', (self.root / "app.py").read_text())

    def test_incomplete_staged_results_block_before_live_mutation(self):
        preview = self.preview()
        executor_parent = type(self.host.executor).__mro__[1]
        with patch.object(executor_parent, "_run_tests", return_value=[]), self.assertRaises(ValueError):
            self.host.apply(preview["request_id"], confirmed=True)
        self.assert_unapplied()

    def test_source_drift_during_staged_tests_blocks_before_live_mutation(self):
        preview = self.preview()
        executor_parent = type(self.host.executor).__mro__[1]
        original = executor_parent._run_tests
        def run_tests(executor, stage, test_ids):
            results = original(executor, stage, test_ids)
            path = self.root / "skills/evolution/candidates.json"
            path.write_text(path.read_text() + "\n")
            return results
        with patch.object(executor_parent, "_run_tests", run_tests), self.assertRaises(ValueError):
            self.host.apply(preview["request_id"], confirmed=True)
        self.assert_unapplied()

    def test_source_drift_during_staging_cleanup_blocks_before_live_mutation(self):
        preview = self.preview()
        executor_parent = type(self.host.executor).__mro__[1]
        execution_module = sys.modules[executor_parent.__module__]
        original_directory = execution_module.tempfile.TemporaryDirectory
        cleanup_ran = Event()
        source = self.root / "skills/evolution/candidates.json"
        target = self.root / "app.py"
        target_writes = []
        original_write_text, original_write_bytes = Path.write_text, Path.write_bytes

        def write_text(path, *args, **kwargs):
            if path == target:
                target_writes.append("write_text")
            return original_write_text(path, *args, **kwargs)

        def write_bytes(path, *args, **kwargs):
            if path == target:
                target_writes.append("write_bytes")
            return original_write_bytes(path, *args, **kwargs)

        class DriftAfterCleanup(original_directory):
            def __exit__(temporary, *args):
                result = super().__exit__(*args)
                # This runs after the prepared after-tests callback. The edit
                # target stays unchanged, so its own snapshot check cannot
                # detect this independently changed Evolution input.
                source.write_text(source.read_text() + "\n")
                cleanup_ran.set()
                return result

        with patch.object(execution_module.tempfile, "TemporaryDirectory", DriftAfterCleanup), \
             patch.object(Path, "write_text", write_text), patch.object(Path, "write_bytes", write_bytes):
            with self.assertRaises(ValueError):
                self.host.apply(preview["request_id"], confirmed=True)
        self.assertTrue(cleanup_ran.is_set(), "Regression never reached staging cleanup")
        self.assertEqual(target_writes, [], "Rejection wrote or restored the live edit target")
        self.assert_unapplied()

    def test_capacity_accounts_for_preparation_bytes_before_apply(self):
        preview = self.preview()
        with patch.object(bridge, "MAX_BYTES", len(json.dumps(preview["evolution_binding"]).encode())):
            with self.assertRaisesRegex(ValueError, "handoff_byte_limit"):
                self.host.apply(preview["request_id"], confirmed=True)
        self.assert_unapplied()

    def test_reload_rejects_rehashed_invalid_preparation(self):
        request_id = self.apply()
        head = self.commit()
        path = self.root / bridge.HANDOFF_PATH
        state = json.loads(path.read_text())
        preparation = state["records"][request_id]["binding"]["preparation"]
        preparation["execution_authority_granted"] = True
        preparation["preparation_fingerprint"] = fingerprint({
            k: v for k, v in preparation.items() if k != "preparation_fingerprint"})
        state["fingerprint"] = fingerprint({k: v for k, v in state.items() if k != "fingerprint"})
        path.write_text(json.dumps(state))
        self.host = ZoeCodeHost(self.root, model=self.model, required_test_bindings=BINDINGS)
        with self.assertRaises(ValueError):
            self.register(request_id, head)
        self.assertFalse((self.root / ci.TRACKING_PATH).exists())

    def test_registration_uses_historical_binding_after_source_and_journal_change(self):
        request_id = self.apply()
        head = self.commit()
        self.append("later-journal")
        # The candidate tree remains immutable even when the workspace moves on.
        (self.root / "skills/evolution/candidates.json").write_text("[]\n")
        self.host = ZoeCodeHost(self.root, model=self.model, required_test_bindings=BINDINGS)
        self.assertEqual(self.register(request_id, head)["candidate_head_sha"], head)

    def test_prepared_and_legacy_handoffs_reload_together(self):
        prepared_request = self.apply()
        prepared_head = self.commit()
        self.model.content = 'def greet():\n    return "legacy"\n'
        legacy = self.runner.execute()["proposal"]
        preview = self.host.preview_evolution(legacy, repository=fixtures.REPO, declared_paths=["app.py"])
        result = self.host.apply(preview["request_id"], confirmed=True)
        self.assertEqual(result["evolution_registration"]["state"], "awaiting_candidate_commit")
        legacy_head = self.commit()
        self.host = ZoeCodeHost(self.root, model=self.model, required_test_bindings=BINDINGS)
        self.assertEqual(self.register(prepared_request, prepared_head)["candidate_head_sha"], prepared_head)
        self.assertEqual(self.register(preview["request_id"], legacy_head)["candidate_head_sha"], legacy_head)
        self.assertEqual(self.host.ledger.verify()["record_count"], 2)

    def test_retention_failure_preserves_applied_truth_and_prevents_replay(self):
        preview = self.preview()
        with patch.object(self.host.evolution, "retain", side_effect=OSError("fixture disk failure")):
            result = self.host.apply(preview["request_id"], confirmed=True)
        self.assertTrue(result["ok"] and result["applied"] and result["workspace_mutated"])
        self.assertEqual(result["evolution_registration"]["state"], "retention_failed")
        with self.assertRaisesRegex(ValueError, "proposal_not_found_or_expired"):
            self.host.apply(preview["request_id"], confirmed=True)
        with self.assertRaisesRegex(ValueError, "applied_handoff_required"):
            self.register(preview["request_id"], self.commit())

    def test_approval_signature_covers_entire_prepared_binding(self):
        preview = self.preview()
        approval = self.host.executor.issue_approval(preview)
        material = self.host.executor._approved_material(preview)
        self.assertEqual(material["evolution_binding"], preview["evolution_binding"])
        self.assertEqual(self.host.executor._verify_approval(material, approval, approval["issued_at"]),
                         approval["nonce"])
        # Keep the request identity, edits and tests unchanged. Changing only
        # the signed provenance must fail the existing approval digest check.
        material["evolution_binding"]["repository"] = "other/repo"
        with self.assertRaisesRegex(ValueError, "approval_preview_mismatch"):
            self.host.executor._verify_approval(material, approval, approval["issued_at"])
        altered = deepcopy(preview)
        altered["evolution_binding"]["preparation"]["preparation_fingerprint"] = "0" * 64
        with self.assertRaises(ValueError):
            self.host.executor.apply(altered, approval)
        self.assert_unapplied()

    def test_thread_journal_writer_cannot_cross_final_check_and_execution(self):
        preview = self.preview()
        attempted, finished = Event(), Event()
        errors = []
        def writer():
            attempted.set()
            try:
                self.append("concurrent-thread")
            except BaseException as exc:
                errors.append(exc)
            finally:
                finished.set()
        thread = Thread(target=writer, daemon=True)
        original_approval = self.host.executor.issue_approval
        original_apply = self.host.executor.apply
        def issue_approval(value):
            thread.start()
            self.assertTrue(attempted.wait(3))
            self.assertFalse(finished.wait(.1), "Journal changed after final freshness check")
            return original_approval(value)
        def execute(*args, **kwargs):
            self.assertFalse(finished.is_set(), "Journal writer crossed approval/execution boundary")
            return original_apply(*args, **kwargs)
        try:
            with patch.object(self.host.executor, "issue_approval", side_effect=issue_approval), \
                 patch.object(self.host.executor, "apply", side_effect=execute):
                result = self.host.apply(preview["request_id"], confirmed=True)
        finally:
            if thread.ident is not None:
                thread.join(timeout=5)
        self.assertFalse(thread.is_alive(), "Journal writer deadlocked with host apply")
        self.assertFalse(errors, errors)
        self.assertTrue(finished.is_set())
        self.assertEqual(result["evolution_registration"]["state"], "awaiting_candidate_commit")

    def test_process_journal_writer_is_serialized_until_apply_finishes(self):
        preview = self.preview()
        processes = []
        original = self.host.executor.issue_approval
        script = (
            "import sys\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "from skills.evolution.evolution_journal import EvolutionJournal\n"
            "print('attempting', flush=True)\n"
            "EvolutionJournal(sys.argv[2]).append(candidate_id='prepared_fixture', "
            "proposal_fingerprint='a'*64, outcome='success', validation_passed=True, "
            "rollback_performed=False, starting_confidence=.8, evidence={'fixture_event':'process'})\n"
            "print('finished', flush=True)\n"
        )
        def issue_approval(value):
            proc = subprocess.Popen(
                [sys.executable, "-B", "-c", script, str(fixtures.ROOT), str(self.journal.path)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            processes.append(proc)
            self.assertTrue(select.select([proc.stdout], [], [], 3)[0], "Writer never reached journal append")
            self.assertEqual(proc.stdout.readline().strip(), "attempting")
            self.assertFalse(select.select([proc.stdout], [], [], .1)[0], "Process wrote during approval")
            self.assertIsNone(proc.poll())
            return original(value)
        try:
            with patch.object(self.host.executor, "issue_approval", side_effect=issue_approval):
                result = self.host.apply(preview["request_id"], confirmed=True)
            output, error = processes[0].communicate(timeout=5)
            self.assertEqual(processes[0].returncode, 0, error)
            self.assertIn("finished", output)
            self.assertEqual(result["evolution_registration"]["state"], "awaiting_candidate_commit")
        finally:
            for proc in processes:
                if proc.poll() is None:
                    proc.kill()
                proc.communicate(timeout=5)

    def test_contended_journal_lock_times_out_before_mutation_without_deadlock(self):
        preview = self.preview()
        outcomes = []
        def apply():
            try:
                outcomes.append(self.host.apply(preview["request_id"], confirmed=True))
            except BaseException as exc:
                outcomes.append(exc)
        started = time.monotonic()
        with write_lock(self.journal.path):
            thread = Thread(target=apply, daemon=True)
            thread.start()
            thread.join(timeout=4)
            timed_out_before_release = not thread.is_alive()
        thread.join(timeout=5)
        self.assertTrue(timed_out_before_release, "Host blocked indefinitely on the journal lock")
        self.assertFalse(thread.is_alive(), "Host remained deadlocked after releasing the journal")
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(len(outcomes), 1)
        self.assertIsInstance(outcomes[0], ValueError, outcomes)
        self.assertRegex(str(outcomes[0]), "lock.*timeout|timeout.*lock")
        self.assert_unapplied()


if __name__ == "__main__":
    unittest.main()
