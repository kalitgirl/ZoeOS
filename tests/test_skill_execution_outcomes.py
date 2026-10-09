"""Keep pending backend jobs distinct from callback success and failure."""
from pathlib import Path
import tempfile
import unittest

from zoeos_integration.execution_learning import ExecutionLearningLedger
from zoeos_integration.skill_execution import SkillExecutionController, SkillExecutionError
from zoeos_integration.skill_registry import SkillRegistry, SkillSpec


class SkillExecutionOutcomeTests(unittest.TestCase):
    def setUp(self):
        self.registry = SkillRegistry([SkillSpec("test", "Test", "Test", "Exercise trusted callback")])
        self.events = []
        self.controller = SkillExecutionController(self.registry, healthy_skills={"test"}, event_hook=self.events.append)

    def test_successful_callbacks_keep_existing_success_contract(self):
        receipt = self.controller.execute("test", lambda _: {"answer": 42})
        self.assertEqual(receipt.status, "succeeded")
        self.assertTrue(receipt.succeeded)
        self.assertEqual(receipt.result_summary, {"answer": 42})
        self.assertEqual(self.events[0]["status"], "succeeded")

    def test_ordinary_exceptions_keep_existing_failure_contract(self):
        def fail(_):
            raise RuntimeError("ordinary failure")
        receipt = self.controller.execute("test", fail)
        self.assertEqual(receipt.status, "failed")
        self.assertFalse(receipt.succeeded)
        self.assertEqual(receipt.result_summary, {})
        self.assertEqual(receipt.error, "RuntimeError: ordinary failure")

    def test_structured_failure_retains_safe_executor_details(self):
        def fail(_):
            raise SkillExecutionError("Backend failed", result_summary={"ok": False, "status": "failed", "error": "execution_failed", "prompt_id": "job-1"})
        receipt = self.controller.execute("test", fail)
        self.assertEqual(receipt.status, "failed")
        self.assertFalse(receipt.succeeded)
        self.assertEqual(receipt.result_summary["prompt_id"], "job-1")

    def test_pending_is_recorded_by_learning_ledger_without_success_or_failure(self):
        def pending(_):
            raise SkillExecutionError("Job is still running", pending=True,
                                      result_summary={"ok": False, "status": "pending", "prompt_id": "job-2", "can_resubmit": False})
        with tempfile.TemporaryDirectory() as directory:
            ledger = ExecutionLearningLedger(Path(directory) / "executions.jsonl")
            self.controller.event_hook = ledger
            receipt = self.controller.execute("test", pending)
            self.assertEqual(receipt.status, "pending")
            self.assertTrue(receipt.started)
            self.assertFalse(receipt.succeeded)
            self.assertIsNone(receipt.error)
            self.assertTrue(ledger.verify_integrity().ok)
            self.assertEqual(ledger.summarize()["by_status"], {"pending": 1})
            self.assertFalse(ledger.read()[0]["succeeded"])
            self.assertEqual(ledger.learning_signals(min_count=1), [])


if __name__ == "__main__":
    unittest.main()
