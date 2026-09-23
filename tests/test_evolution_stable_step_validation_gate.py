from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import unittest

from skills.evolution.stable_step_orchestrator import StableStepOrchestrator
from skills.evolution.stable_step_validation_gate import (
    EXTERNAL_PACKAGED_GATE,
    EXTERNAL_SMOKE_SWEEP,
    SCHEMA,
    StableStepValidationGate,
    StableStepValidationGateError,
)


ROOT = Path(__file__).resolve().parents[1]


class StableStepValidationGateTests(unittest.TestCase):
    def setUp(self):
        self.orchestrator = StableStepOrchestrator(ROOT)
        self.gate = StableStepValidationGate(self.orchestrator)

    def test_current_stable_handoff_becomes_deterministic_nonexecuting_plan(self):
        plan = self.gate.prepare_validation_plan()
        self.assertEqual(plan["schema"], SCHEMA)
        self.assertEqual(plan["state"], "planned_not_executed")
        self.assertTrue(plan["steps"])
        self.assertTrue(self.gate.verify_current(plan).ok)
        self.assertTrue(all(step["executed"] is False for step in plan["steps"]))
        self.assertTrue(all(step["status"] == "pending" for step in plan["steps"]))
        self.assertTrue(all(step["execution_allowed_here"] is False for step in plan["steps"]))
        self.assertTrue(all(value is False for value in plan["authority"].values()))
        self.assertEqual(
            plan["stable"]["artifact_sha256"],
            self.orchestrator.inspect_latest()["artifact_sha256"],
        )

    def test_known_python_test_shapes_are_classified_without_execution(self):
        smoke = self.gate.classify_requirement(
            "python tests/smoke_test_v0940p15_release_integrity.py"
        )
        self.assertEqual(smoke["executor_kind"], "trusted_python_smoke_test")
        self.assertEqual(smoke["argv"], ["python", "tests/smoke_test_v0940p15_release_integrity.py"])
        self.assertFalse(smoke["execution_allowed_here"])

        unittest_step = self.gate.classify_requirement(
            "python -m unittest discover -s tests -p 'test_evolution*.py' -v"
        )
        self.assertEqual(unittest_step["executor_kind"], "trusted_python_unittest")
        self.assertIn("test_evolution*.py", unittest_step["argv"])
        self.assertFalse(unittest_step["execution_allowed_here"])

    def test_external_sweeps_are_evidence_gates_not_commands(self):
        sweep = self.gate.classify_requirement(EXTERNAL_SMOKE_SWEEP)
        packaged = self.gate.classify_requirement(EXTERNAL_PACKAGED_GATE)
        self.assertEqual(sweep["executor_kind"], "external_smoke_sweep")
        self.assertEqual(packaged["executor_kind"], "external_github_gate")
        self.assertIsNone(sweep["argv"])
        self.assertIsNone(packaged["argv"])
        self.assertTrue(sweep["evidence_required"])
        self.assertTrue(packaged["evidence_required"])

    def test_shell_syntax_and_inline_python_fail_closed(self):
        bad = (
            "python tests/smoke_test_v0940p15_release_integrity.py; echo unsafe",
            "python tests/smoke_test_v0940p15_release_integrity.py && echo unsafe",
            "python -c print(1)",
            "bash tests/run.sh",
        )
        for command in bad:
            with self.subTest(command=command):
                with self.assertRaises(StableStepValidationGateError):
                    self.gate.classify_requirement(command)

    def test_tampered_plan_is_rejected(self):
        plan = self.gate.prepare_validation_plan()
        tampered = deepcopy(plan)
        tampered["steps"][0]["executed"] = True
        verification = self.gate.verify_current(tampered)
        self.assertFalse(verification.ok)
        self.assertIn("stable_step_validation_plan_fingerprint_mismatch", verification.reasons)
        self.assertIn("stable_step_validation_plan_not_current", verification.reasons)

    def test_constructor_rejects_non_orchestrator(self):
        with self.assertRaises(StableStepValidationGateError):
            StableStepValidationGate(object())


if __name__ == "__main__":
    unittest.main()
