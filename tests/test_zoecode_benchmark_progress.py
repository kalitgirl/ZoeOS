"""Progress/diagnostic regressions. All generated responses here are synthetic."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from benchmarks.zoecode import evaluate as bench
from benchmarks.zoecode import run_baselines as runner
from zoeos_integration.zoecode_model import LocalModelResponseError
from test_zoecode_benchmark import FakeGrader, FakeModel, IMAGE


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.weights = self.root / "fixture.gguf"
        self.weights.write_bytes(b"synthetic artifact, not weights")
        self.profile = {"model_name": "fixture", "weights_sha256": bench.file_digest(self.weights),
                        "quantization": "fixture", "context_tokens": 4096,
                        "runtime_version": "fixture", "hardware": "fixture"}

    def evaluate(self, model=None, grader=None, **kwargs):
        return bench.evaluate(self.profile, self.weights, IMAGE, repeats=3,
                              _model=model or FakeModel(), _grader=grader or FakeGrader(), **kwargs)

    def assert_sealed(self, report):
        body = dict(report)
        self.assertEqual(body.pop("report_sha256"), bench.digest(body))

    def test_progress_is_sealed_incomplete_until_final_integrity_checks(self):
        snapshots = []
        report = self.evaluate(progress=snapshots.append)
        self.assertEqual(snapshots[-1]["rows"], report["rows"])
        self.assertEqual(snapshots[-1]["status"], "incomplete")
        self.assertEqual(report["status"], "complete")
        self.assertIsNone(report["active_attempt"])
        self.assertEqual(len(report["rows"]), 9)
        self.assertEqual(snapshots[0]["rows"], [])
        self.assertTrue(any(s["active_attempt"] is not None for s in snapshots))
        for snapshot in snapshots:
            self.assert_sealed(snapshot)
            self.assertEqual(snapshot["evidence_kind"], "synthetic_self_test")
            if snapshot["status"] != "complete":
                self.assertIsNone(snapshot["summary"]["resolved_fraction"])

    def test_checkpoint_receiver_cannot_mutate_evaluation(self):
        def corrupt(snapshot):
            snapshot["rows"].clear()
            snapshot["model_profile"]["model_name"] = "corrupted"
            snapshot["claims"]["codex_parity_established"] = True
        report = self.evaluate(progress=corrupt)
        self.assertEqual(len(report["rows"]), 9)
        self.assertEqual(report["model_profile"]["model_name"], "fixture")
        self.assertFalse(report["claims"]["codex_parity_established"])
        self.assert_sealed(report)

    def interrupted_model(self, stage_to_stop, exception):
        model = FakeModel()
        original = model.generate
        def generate(stage, payload, schema):
            result = original(stage, payload, schema)
            if model.task_id == "stable_unique" and stage == stage_to_stop:
                raise exception
            return result
        model.generate = generate
        return model

    def test_budget_preserves_completed_and_interrupted_attempts_at_each_stage(self):
        for stage in ("prompt_to_spec", "change_plan", "implementation"):
            with self.subTest(stage=stage):
                snapshots = []
                report = self.evaluate(model=self.interrupted_model(stage, runner.BudgetExpired()),
                                       progress=snapshots.append)
                self.assertEqual(report["status"], "incomplete")
                self.assertEqual(report["blocker"], "time_budget_exhausted")
                self.assertEqual(len(report["rows"]), 2)
                self.assertTrue(report["rows"][0]["passed"])
                self.assertIsNone(report["rows"][1]["passed"])
                self.assertEqual(report["rows"][1]["failure_stage"], stage)
                self.assertEqual(report["rows"][1]["failure_code"], "time_budget_exhausted")
                self.assertIsNone(report["summary"]["resolved_fraction"])
                self.assertEqual(snapshots[-1], report)
                self.assert_sealed(report)
                with self.assertRaisesRegex(ValueError, "complete_v1_report_required"):
                    bench.compare(report, report)

    def test_budget_during_grading_is_unscored_not_incorrect_code(self):
        grader = FakeGrader()
        grader.grade = MagicMock(side_effect=runner.BudgetExpired())
        report = self.evaluate(grader=grader)
        self.assertTrue(report["rows"][0]["preview_valid"])
        self.assertIsNone(report["rows"][0]["passed"])
        self.assertEqual(report["rows"][0]["failure_stage"], "grading")
        self.assertEqual(report["summary"]["attempted"], 1)
        self.assertIsNone(report["summary"]["resolved_fraction"])

    def test_preflight_and_postflight_deadlines_do_not_fabricate_complete_scores(self):
        grader = FakeGrader()
        grader.preflight = MagicMock(side_effect=runner.BudgetExpired())
        before = self.evaluate(grader=grader)
        self.assertEqual(before["rows"], [])
        with patch.object(bench, "source_fingerprint", side_effect=["a" * 64, runner.BudgetExpired()]):
            after = self.evaluate()
        self.assertEqual(len(after["rows"]), 9)
        for report in (before, after):
            self.assertEqual(report["status"], "incomplete")
            self.assertEqual(report["blocker"], "time_budget_exhausted")
            self.assertIsNone(report["summary"]["resolved_fraction"])
            self.assert_sealed(report)

    def test_keyboard_interrupt_checkpoints_then_propagates(self):
        snapshots = []
        with self.assertRaises(KeyboardInterrupt):
            self.evaluate(model=self.interrupted_model("change_plan", KeyboardInterrupt()),
                          progress=snapshots.append)
        report = snapshots[-1]
        self.assertEqual(report["blocker"], "interrupted")
        self.assertEqual(len(report["rows"]), 2)
        self.assertIsNone(report["rows"][-1]["passed"])
        self.assertIsNone(report["summary"]["resolved_fraction"])
        self.assert_sealed(report)

    def test_checkpoint_disk_error_propagates_instead_of_scoring_model_failure(self):
        def unavailable(snapshot):
            if snapshot["rows"]:
                raise OSError("private disk detail")
        with self.assertRaises(OSError):
            self.evaluate(progress=unavailable)

    def test_schema_rejection_category_excludes_untrusted_field_names(self):
        model = FakeModel()
        original = model.generate
        def bad_schema(stage, payload, schema):
            result = original(stage, payload, schema)
            result["private_user_supplied_secret"] = "private source text"
            return result
        model.generate = bad_schema
        report = self.evaluate(model=model)
        self.assertEqual(report["summary"]["resolved_fraction"], 0)
        for row in report["rows"]:
            self.assertEqual(row["failure_code"], "spec_unknown_keys")
            self.assertEqual(row["failure_stage"], "prompt_to_spec")
        self.assertNotIn("private", json.dumps(report))

    def test_hash_validation_stays_strict_and_reports_specific_category(self):
        model = FakeModel()
        original = model.generate
        def wrong_hash(stage, payload, schema):
            result = original(stage, payload, schema)
            if stage == "implementation":
                result["edits"][0]["base_sha256"] = "0" * 64
            return result
        model.generate = wrong_hash
        grader = FakeGrader()
        with patch.object(grader, "grade") as grade:
            report = self.evaluate(model=model, grader=grader)
        grade.assert_not_called()
        for row in report["rows"]:
            self.assertEqual(row["failure_code"], "implementation_base_sha256_mismatch")
            self.assertEqual(row["failure_stage"], "implementation")
        self.assertEqual(report["summary"]["resolved_fraction"], 0)

    def test_only_known_rejection_codes_and_typed_transport_causes_are_recorded(self):
        self.assertEqual(bench.safe_failure_code(ValueError("implementation_base_sha256_mismatch:/private/path")),
                         "implementation_base_sha256_mismatch")
        for text in ("user_secret", "unknown:private", "implementation_base_sha256_mismatch_private"):
            self.assertEqual(bench.safe_failure_code(ValueError(text)), "validation_rejected")
        wrapper = ValueError("structured_generation_failed:implementation:LocalModelResponseError")
        wrapper.__cause__ = LocalModelResponseError("local_model_content_invalid_json:private")
        self.assertEqual(bench.safe_failure_code(wrapper), "local_model_content_invalid_json")

    def test_checkpoint_recovery_invalidates_even_completed_score(self):
        path = self.root / "report.json"
        runner.save_json(path, self.evaluate())
        self.assertTrue(runner.retain_incomplete_report(path, "model_server_cleanup_unconfirmed"))
        report = bench.read_json(path)
        self.assertEqual(report["summary"]["tasks_resolved"], 9)
        self.assertEqual(report["blocker"], "model_server_cleanup_unconfirmed")
        self.assertEqual(report["status"], "incomplete")
        self.assertIsNone(report["summary"]["resolved_fraction"])
        self.assert_sealed(report)

    def test_missing_or_tampered_checkpoint_is_not_accepted_as_progress(self):
        path = self.root / "missing.json"
        self.assertFalse(runner.retain_incomplete_report(path, "interrupted"))
        report = self.evaluate()
        report["rows"][0]["passed"] = False
        runner.save_json(path, report)
        with self.assertRaisesRegex(runner.BaselineError, "checkpoint_checksum_mismatch"):
            runner.retain_incomplete_report(path, "interrupted")

    def test_supervisor_retains_checkpoint_when_evaluate_does_not_return(self):
        manifest = bench.read_json(runner.HERE / "cpu_baselines.json")
        manifest_path = self.root / "manifest.json"
        runner.save_json(manifest_path, manifest)
        binary = self.root / "llama-server"
        binary.write_bytes(b"fixture only, never executed")
        complete = self.evaluate()
        checkpoint = deepcopy(complete)
        checkpoint["status"] = "running"
        checkpoint["rows"] = checkpoint["rows"][:1]
        checkpoint["active_attempt"] = {"task_id": "stable_unique", "repeat": 0}
        checkpoint = bench.seal_report(checkpoint)

        def stop_evaluation(*args, **kwargs):
            is_second = args[0]["model_name"] == manifest["models"][1]["id"]
            kwargs["progress"](deepcopy(complete if is_second else checkpoint))
            saved = bench.read_json(self.root / "output" / (args[0]["model_name"] + ".report.json"))
            self.assertEqual(saved["status"], "running")
            self.assertIsNone(saved["summary"]["resolved_fraction"])
            if is_second:
                self.assertEqual(saved["blocker"], "model_cleanup_pending")
            raise runner.BudgetExpired()

        hardware = {"system": "Linux", "machine": "x86_64", "cpu": "fixture",
                    "logical_cpus": 2, "physical_ram_bytes": 8_000_000_000}
        with patch.object(runner, "verify_grader"), patch.object(runner, "hardware_info", return_value=hardware), \
             patch.object(runner, "download"), patch.object(runner, "extract_runtime", return_value=binary), \
             patch.object(runner.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=b"version: 11115")), \
             patch.object(runner, "supervised_server"), patch.object(runner, "wait_ready", return_value=.1), \
             patch.object(runner.bench, "evaluate", side_effect=stop_evaluation):
            session = runner.run(manifest_path, self.root / "work", self.root / "output", IMAGE)
        self.assertEqual(session["status"], "incomplete")
        self.assertIsNone(session["comparison"])
        for index, model in enumerate(session["models"]):
            self.assertEqual(model["failure_stage"], "evaluating")
            self.assertEqual(model["blocker"], "time_budget_exhausted")
            report = bench.read_json(self.root / "output" / model["report_file"])
            self.assertEqual(len(report["rows"]), 1 if index == 0 else 9)
            self.assertIsNone(report["summary"]["resolved_fraction"])
            if index == 0:
                self.assertEqual(report["active_attempt"]["task_id"], "stable_unique")
            else:
                self.assertIsNone(report["active_attempt"])
            self.assert_sealed(report)


if __name__ == "__main__":
    unittest.main()
