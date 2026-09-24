"""Bounded diagnostic orchestration tests; no real inference or model scores."""
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from benchmarks.zoecode import run_baselines as runner

IMAGE = "sha256:" + "d" * 64


class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.manifest = runner.bench.read_json(runner.HERE / "cpu_baselines.json")
        self.manifest_path = self.root / "manifest.json"
        runner.save_json(self.manifest_path, self.manifest)
        self.selected = self.manifest["models"][0]["id"]

    def run_fixture(self, report):
        hardware = {"system": "Linux", "machine": "x86_64", "cpu": "fixture",
                    "logical_cpus": 2, "physical_ram_bytes": 8_000_000_000}
        with ExitStack() as stack:
            stack.enter_context(patch.object(runner, "hardware_info", return_value=hardware))
            stack.enter_context(patch.object(runner, "verify_grader"))
            download = stack.enter_context(patch.object(runner, "download"))
            stack.enter_context(patch.object(runner, "extract_runtime", return_value=self.root / "fixture-server"))
            stack.enter_context(patch.object(runner.bench, "file_digest", return_value="a" * 64))
            stack.enter_context(patch.object(runner.subprocess, "run",
                                            return_value=SimpleNamespace(returncode=0, stdout=b"version 11115")))
            stack.enter_context(patch.object(runner, "supervised_server"))
            stack.enter_context(patch.object(runner, "wait_ready", return_value=.1))
            evaluate = stack.enter_context(patch.object(runner.bench, "evaluate", return_value=deepcopy(report)))
            compare = stack.enter_context(patch.object(runner.bench, "compare"))
            session = runner.run(self.manifest_path, self.root / "work", self.root / "output", IMAGE,
                                 diagnostic_model=self.selected)
        return session, download, evaluate, compare

    def test_unknown_model_fails_before_directories_or_download(self):
        with patch.object(runner, "download") as download, self.assertRaisesRegex(ValueError, "pinned_manifest"):
            runner.run(self.manifest_path, self.root / "work", self.root / "output", IMAGE,
                       diagnostic_model="untrusted-model")
        download.assert_not_called()
        self.assertFalse((self.root / "work").exists())

    def test_diagnostic_selects_one_pinned_model_and_preserves_manifest_settings(self):
        report = {"status": "incomplete", "blocker": "fixture_only", "summary": {},
                  "evidence_kind": "synthetic_self_test"}
        session, download, evaluate, compare = self.run_fixture(report)
        self.assertEqual(session["evidence_kind"], "supervised_local_cpu_diagnostic")
        self.assertEqual(session["selected_model_ids"], [self.selected])
        self.assertEqual(session["session_budget_seconds"], 600)
        self.assertEqual(session["settings"]["repeats"], 1)
        self.assertEqual(evaluate.call_args.kwargs["repeats"], 1)
        self.assertEqual(download.call_count, 2)  # Pinned runtime plus exactly one model.
        self.assertEqual(download.call_args_list[1].args[0], self.manifest["models"][0])
        self.assertEqual(runner.bench.read_json(self.manifest_path)["settings"]["repeats"], 3)
        self.assertEqual(session["status"], "incomplete")
        self.assertEqual(session["blocker"], "complete_diagnostic_report_required")
        self.assertIsNone(session["comparison"])
        compare.assert_not_called()

    def test_diagnostic_cannot_accept_an_unvalidated_complete_report(self):
        report = {"status": "complete", "blocker": None, "summary": {},
                  "evidence_kind": "synthetic_self_test", "rows": []}
        session, _, _, compare = self.run_fixture(report)
        self.assertEqual(session["status"], "incomplete")
        self.assertIsNone(session["comparison"])
        compare.assert_not_called()

    def test_cli_passes_explicit_diagnostic_selection_and_failure_status(self):
        with patch.object(runner, "run", return_value={"status": "incomplete", "blocker": "fixture_only"}) as run:
            result = runner.main(["--work-dir", "work", "--output-dir", "output", "--grader-image", IMAGE,
                                  "--diagnostic-model", self.selected])
        self.assertEqual(result, 2)
        self.assertEqual(run.call_args.kwargs["diagnostic_model"], self.selected)


if __name__ == "__main__":
    unittest.main()
