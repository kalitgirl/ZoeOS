"""Exercise the shipped HTTP route, session gate and actual host binding locally."""
from contextlib import ExitStack
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

from skills.evolution.evolution_journal import EvolutionJournal
from skills.evolution.learning_snapshot import EvolutionLearningSnapshot
from skills.evolution.service import EvolutionRunner, PERMISSIONS, chat_payload
from skills.evolution.safe_evolution_proposal_engine import VERSION
from skills.evolution.snapshot_bound_proposal import SnapshotBoundProposalPreparer
from zoeos_integration.cognitive_session import CognitiveTransport, SkillBinding, ZoeCognitiveSession
from zoeos_integration.execution_learning import ExecutionLearningLedger
from zoeos_ui.runtime import ZoeVisualRuntime
from test_evolution import receipt


class EvolutionHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from zoeos_ui import server
        cls.server = server
        cls.production_binding = server.COGNITIVE.bindings["evolution"]
        cls.temp = tempfile.TemporaryDirectory()
        path = Path(cls.temp.name)
        cls.runner = EvolutionRunner(server.PROJECT_ROOT, execution_path=path / "execution.jsonl", outcome_path=path / "outcomes.jsonl")
        cls.runner.evolution_path = path / "isolated-evolution.json"
        cls.ledger = ExecutionLearningLedger(cls.runner.execution_path)
        cls.ledger.append_receipt(receipt())
        cls.session = ZoeCognitiveSession(server.SKILL_REGISTRY, server.ORCHESTRATOR, transport=CognitiveTransport(),
                                         execution_event_hook=cls.ledger, bindings={
            "evolution": SkillBinding(cls.runner.execute, PERMISSIONS, payload_builder=chat_payload),
        })
        cls.stack = ExitStack()
        cls.stack.enter_context(patch.object(server, "EVOLUTION", cls.runner))
        cls.stack.enter_context(patch.object(server, "COGNITIVE", cls.session))
        cls.stack.enter_context(patch.object(server, "RUNTIME", ZoeVisualRuntime(cognitive_session=cls.session)))
        cls.http = ThreadingHTTPServer(("127.0.0.1", 0), server.ZoeHandler)
        cls.thread = Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.thread.join(timeout=5)
        cls.http.server_close()
        cls.stack.close()
        cls.temp.cleanup()

    def request(self, path, message=None, *, authorized=False, origin=None):
        headers = {"Content-Type": "application/json"}
        if authorized:
            headers["X-ZoeOS-Owner-Token"] = self.server.OWNER_SESSION.token
        if origin:
            headers["Origin"] = origin
        connection = HTTPConnection("127.0.0.1", self.http.server_port, timeout=5)
        try:
            connection.request("POST" if message is not None else "GET", path,
                               json.dumps({"message": message}) if message is not None else None, headers)
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def test_host_registers_real_binding(self):
        result = self.production_binding.executor(self.production_binding.payload_builder("/skill evolution help"))
        self.assertEqual(result["skill_id"], "evolution")
        self.assertEqual(result["component_version"], VERSION)
        self.assertIn("files.read", self.production_binding.permissions)
        self.assertTrue(self.session.health()["executor_bindings"]["evolution"]["healthy"])

    def test_imported_ci_failure_is_visible_through_owner_chat_and_real_receipt(self):
        from skills.evolution.ci_learning import CILearningSync, register_change
        from test_evolution_ci import FixtureGitHub, api_run, BASE, HEAD, REPO
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            proposal = self.runner.execute()["proposal"]
            register_change(root, proposal, repository=REPO, baseline_commit_sha=BASE,
                            candidate_head_sha=HEAD, autonomy_decision="allow")
            sync = CILearningSync(root, client=FixtureGitHub([api_run(conclusion="failure")]))
            self.assertEqual(sync.sync_once()["imported"], 1)
            with patch.object(self.runner, "evolution_path", sync.journal.path), patch.object(self.runner, "ci_sync", sync):
                status, result = self.request("/api/chat", "Review your development progress", authorized=True)
                self.assertEqual(status, 200)
                self.assertTrue(result["ok"])
                self.assertEqual(result["execution_receipt"]["status"], "succeeded")
                self.assertIn("1 CI outcomes", result["message"])
                self.assertIn("1 failed; ranking adjustment -0.06", result["message"])

    def test_owner_and_origin_gate_covers_explicit_and_natural_requests(self):
        for message in ("What should we improve next?", "/skill evolution propose", "Review your development progress",
                        "/skill evolution prepare", "Prepare my next Evolution step"):
            self.assertEqual(self.request("/api/chat", message)[0], 401)
            self.assertEqual(self.request("/api/chat", message, authorized=True, origin="https://example.invalid")[0], 401)
        self.assertEqual(self.request("/api/evolution/health")[0], 401)
        self.assertEqual(self.request("/api/evolution/health", authorized=True)[0], 200)

    def test_real_proposal_response_and_receipt_survive_repeated_queries(self):
        status, first = self.request("/api/chat", "What should we improve next?", authorized=True)
        self.assertEqual(status, 200)
        self.assertTrue(first["ok"], first)
        self.assertEqual(first["skill_id"], "evolution")
        receipt = first["execution_receipt"]
        self.assertEqual(receipt["status"], "succeeded")
        proposal = receipt["result_summary"]["proposal"]
        self.assertEqual(proposal["selected_candidate"]["candidate_id"], "diagnose_voice")
        self.assertFalse(proposal["code_modified"])
        self.assertIn("Rollback:", first["message"])
        self.assertIn("avatar", first)
        _, second = self.request("/api/chat", "What should we improve next?", authorized=True)
        self.assertEqual(proposal, second["execution_receipt"]["result_summary"]["proposal"])

    def test_preparation_receipt_preserves_verified_learning_across_repeated_requests(self):
        with tempfile.TemporaryDirectory() as temporary:
            journal = EvolutionJournal(Path(temporary) / "evolution.json")
            journal.append(candidate_id="diagnose_voice", proposal_fingerprint="a" * 64,
                           outcome="success", validation_passed=True, rollback_performed=False,
                           starting_confidence=.75)
            original_journal = journal.path.read_bytes()
            with patch.object(self.runner, "evolution_path", journal.path):
                status, first = self.request("/api/chat", "Prepare my next Evolution step", authorized=True)
                self.assertEqual(status, 200)
                self.assertTrue(first["ok"], first)
                self.assertEqual(first["skill_id"], "evolution")
                execution_receipt = first["execution_receipt"]
                self.assertEqual(execution_receipt["status"], "succeeded")
                summary = execution_receipt["result_summary"]
                self.assertEqual(summary["action"], "prepare")
                self.assertTrue(summary["preparation_verification"]["ok"], summary)
                self.assertTrue(summary["verification"]["ok"], summary)
                preparation = summary["preparation"]
                self.assertTrue(SnapshotBoundProposalPreparer.verify_current(preparation, journal).ok)
                snapshot = preparation["learning_snapshot"]
                self.assertTrue(EvolutionLearningSnapshot(journal).verify_current(snapshot).ok)
                self.assertEqual(preparation["proposal"], summary["proposal"])
                self.assertEqual(preparation["learning_snapshot_fingerprint"], snapshot["snapshot_fingerprint"])
                self.assertEqual(preparation["journal_fingerprint"], snapshot["journal_fingerprint"])
                self.assertEqual(summary["proposal"]["context"]["evidence_source"],
                                 "host_verified_learning_snapshot")
                self.assertEqual(summary["proposal"]["selected_candidate"]["candidate_id"], "diagnose_voice")
                self.assertTrue(preparation["advisory_only"])
                self.assertFalse(preparation["execution_authority_granted"])
                self.assertFalse(preparation["source_modification_allowed"])
                self.assertIn("Rollback:", first["message"])
                self.assertIn("avatar", first)

                _, second = self.request("/api/chat", "/skill evolution prepare", authorized=True)
                self.assertTrue(second["ok"], second)
                self.assertNotEqual(execution_receipt["execution_id"], second["execution_receipt"]["execution_id"])
                self.assertEqual(preparation, second["execution_receipt"]["result_summary"]["preparation"])
                self.assertEqual(journal.path.read_bytes(), original_journal)

    def test_chat_evidence_injection_returns_failed_receipt(self):
        _, result = self.request("/api/chat", '/skill evolution {"verified_outcomes":[{"outcome":"success"}]}', authorized=True)
        self.assertFalse(result["ok"])
        self.assertEqual(result["execution_receipt"]["status"], "failed")

    def test_executor_registration_has_no_http_or_chat_route(self):
        with patch.object(self.server.ZOECODE, "register_evolution_change") as register:
            for path in ("/api/evolution/register_change", "/api/coding/register_evolution_change", "/api/coding/preview_evolution"):
                self.assertEqual(self.request(path, "register", authorized=True)[0], 404)
            _, result = self.request("/api/chat", '/skill evolution register_change ' + 'a' * 40, authorized=True)
            self.assertFalse(result["ok"])
            register.assert_not_called()

    def test_corrupt_journal_is_not_reported_as_a_successful_proposal(self):
        original = self.runner.execution_path.read_bytes()
        try:
            self.runner.execution_path.write_text('{"invalid":true}\n')
            for message in ("What should we improve next?", "/skill evolution prepare"):
                with self.subTest(message=message):
                    _, result = self.request("/api/chat", message, authorized=True)
                    self.assertFalse(result["ok"])
                    self.assertEqual(result["execution_receipt"]["status"], "failed")
                    self.assertNotIn("proposal", result["execution_receipt"]["result_summary"])
                    self.assertNotIn("preparation", result["execution_receipt"]["result_summary"])
        finally:
            self.runner.execution_path.write_bytes(original)

    def test_corrupt_evolution_journal_returns_failed_preparation_receipt(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "evolution.json"
            path.write_text('{"invalid":true}\n')
            with patch.object(self.runner, "evolution_path", path):
                _, result = self.request("/api/chat", "Prepare my next Evolution step", authorized=True)
                self.assertFalse(result["ok"])
                self.assertEqual(result["execution_receipt"]["status"], "failed")
                self.assertNotIn("proposal", result["execution_receipt"]["result_summary"])
                self.assertNotIn("preparation", result["execution_receipt"]["result_summary"])


if __name__ == "__main__":
    unittest.main()
