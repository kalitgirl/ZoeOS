"""Pinned runner unit tests; fixtures are never model-capability measurements."""
from copy import deepcopy
from contextlib import contextmanager
import hashlib
import io
import json
from pathlib import Path
import socket
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from benchmarks.zoecode import run_baselines as runner


IMAGE = "sha256:" + "c" * 64


class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.manifest = {"schema_version": 1,
                         "runtime": {"version": "b11115", "url": "https://github.com/ggml-org/llama.cpp/releases/download/b11115/llama-b11115-bin-ubuntu-x64.tar.gz",
                                     "sha256": "a" * 64, "size_bytes": 32},
                         "models": [{"id": name, "url": f"https://huggingface.co/Qwen/{name}/resolve/" + "f" * 40 + "/model.gguf",
                                     "sha256": checksum * 64, "size_bytes": 16, "quantization": "Q4_K_M"}
                                    for name, checksum in (("first-model", "1"), ("second-model", "2"))],
                         "settings": {"context_tokens": 8192, "threads": 4, "repeats": 3,
                                      "max_tokens": 1024, "timeout_seconds": 300},
                         "grader_image": "python@sha256:" + "3" * 64}
        self.manifest_path = self.root / "manifest.json"
        self.manifest_path.write_text(json.dumps(self.manifest))

    def test_manifest_requires_official_immutable_distinct_artifacts(self):
        self.assertEqual(runner.validate_manifest(self.manifest), self.manifest)
        for section, field, value in (("runtime", "sha256", "latest"),
                                      ("runtime", "size_bytes", True),
                                      ("runtime", "url", "https://evil.example/runtime.tar.gz"),
                                      ("settings", "threads", 0)):
            changed = deepcopy(self.manifest)
            changed[section][field] = value
            with self.subTest(section=section, field=field), self.assertRaises(ValueError):
                runner.validate_manifest(changed)
        for change in ("mutable_revision", "wrong_publisher", "same_hash", "path_id"):
            changed = deepcopy(self.manifest)
            if change == "mutable_revision":
                changed["models"][0]["url"] = changed["models"][0]["url"].replace("f" * 40, "main")
            elif change == "wrong_publisher":
                changed["models"][0]["url"] = changed["models"][0]["url"].replace("/Qwen/", "/untrusted/")
            elif change == "same_hash":
                changed["models"][1]["sha256"] = changed["models"][0]["sha256"]
            else:
                changed["models"][0]["id"] = "../escape"
            with self.subTest(change=change), self.assertRaises(ValueError):
                runner.validate_manifest(changed)

    def response(self, data):
        response = io.BytesIO(data)
        response.read1 = response.read
        response.geturl = lambda: "https://release-assets.githubusercontent.com/fixture"
        response.headers = {"Content-Length": str(len(data))}
        return response

    def test_download_verifies_size_hash_and_removes_partial_failure(self):
        data = b"trusted fixed download fixture"
        artifact = {"url": "https://github.com/test", "sha256": hashlib.sha256(data).hexdigest(), "size_bytes": len(data)}
        target = self.root / "artifact"
        with patch.object(runner, "urlopen", return_value=self.response(data)):
            runner.download(artifact, target)
        self.assertEqual(target.read_bytes(), data)
        target.unlink()
        for changed in ({**artifact, "sha256": "0" * 64}, {**artifact, "size_bytes": len(data) - 1}):
            with patch.object(runner, "urlopen", return_value=self.response(data)), self.assertRaises(runner.BaselineError):
                runner.download(changed, target)
            self.assertFalse(target.exists())
            self.assertFalse(target.with_name("artifact.partial").exists())

    def test_download_rejects_oversize_without_content_length(self):
        response = self.response(b"too large")
        response.headers = {}
        with patch.object(runner, "urlopen", return_value=response), self.assertRaisesRegex(runner.BaselineError, "size_mismatch"):
            runner.download({"url": "https://github.com/test", "sha256": "a" * 64, "size_bytes": 3}, self.root / "artifact")

    def test_archive_cannot_escape_runtime_directory(self):
        archive = self.root / "runtime.tar.gz"
        with tarfile.open(archive, "w:gz") as bundle:
            entry = tarfile.TarInfo("../escaped")
            entry.size = 1
            bundle.addfile(entry, io.BytesIO(b"x"))
        with self.assertRaises(tarfile.FilterError):
            runner.extract_runtime(archive, self.root / "extracted")
        self.assertFalse((self.root / "escaped").exists())

    def test_server_cleanup_runs_after_evaluation_failure_and_interrupt(self):
        for failure in (RuntimeError("test fixture"), KeyboardInterrupt()):
            process = MagicMock()
            process.poll.return_value = None
            with patch.object(runner, "require_free_port"), patch.object(runner.subprocess, "Popen", return_value=process) as popen:
                with self.assertRaises(type(failure)):
                    with runner.supervised_server(Path("/runtime/llama-server"), Path("/weights/model.gguf"),
                                                  self.manifest["models"][0], self.manifest["settings"]):
                        raise failure
            process.terminate.assert_called_once()
            process.wait.assert_called_once_with(timeout=10)
            self.assertFalse(popen.call_args.kwargs["shell"])
            self.assertEqual(set(popen.call_args.kwargs["env"]), {"PATH", "LANG", "LD_LIBRARY_PATH"})

    def test_unresponsive_server_is_killed_and_reaped(self):
        process = MagicMock()
        process.poll.return_value = None
        process.wait.side_effect = [subprocess.TimeoutExpired("fixture", 10), 0]
        runner.stop_server(process)
        process.kill.assert_called_once()
        self.assertEqual(process.wait.call_count, 2)

    def test_premature_process_exit_is_not_ready(self):
        process = MagicMock()
        process.poll.return_value = 1
        with patch.object(runner, "LocalStructuredModel") as client, self.assertRaisesRegex(runner.BaselineError, "exited_before_ready"):
            runner.wait_ready(process, "fixture")
        client.return_value.health.assert_not_called()

    def test_occupied_port_refuses_to_adopt_existing_server(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            with patch.object(runner, "PORT", listener.getsockname()[1]), self.assertRaisesRegex(runner.BaselineError, "port_in_use"):
                runner.require_free_port()

    def test_grader_local_id_must_match_pinned_manifest_digest(self):
        result = {"returncode": 0, "timed_out": False, "output_limit": False,
                  "output": json.dumps(["python@sha256:" + "4" * 64]).encode()}
        with patch.object(runner, "DockerGrader") as grader, patch.object(runner, "bounded_run", return_value=result):
            grader.return_value.docker = "docker"
            with self.assertRaisesRegex(runner.BaselineError, "digest_mismatch"):
                runner.verify_grader(IMAGE, self.manifest["grader_image"])
            grader.return_value.preflight.assert_not_called()

    def test_download_failure_preserves_incomplete_session_without_fake_score(self):
        with patch.object(runner, "hardware_info", return_value={"system": "Linux", "machine": "x86_64", "cpu": "fixture",
                                                               "logical_cpus": 4, "physical_ram_bytes": 1024}), \
             patch.object(runner, "verify_grader"), patch.object(runner, "download", side_effect=runner.BaselineError("hash_mismatch")), \
             patch.object(runner.bench, "evaluate") as evaluate:
            session = runner.run(self.manifest_path, self.root / "work", self.root / "output", IMAGE)
        self.assertEqual(session["status"], "incomplete")
        self.assertEqual(session["blocker"], "hash_mismatch")
        self.assertIsNone(session["comparison"])
        self.assertEqual(json.loads((self.root / "output/session.json").read_text()), session)
        evaluate.assert_not_called()

    def test_overlapping_or_nonempty_workspaces_rejected(self):
        directory = self.root / "work"
        directory.mkdir()
        (directory / "prior-result").write_text("preserve me")
        for work, output in ((directory, self.root / "output"), (directory, directory / "output")):
            with self.assertRaises(ValueError):
                runner.run(self.manifest_path, work, output, IMAGE)
        self.assertEqual((directory / "prior-result").read_text(), "preserve me")

    def test_budget_expiry_preserves_partial_reports_and_failed_session(self):
        process = MagicMock()

        @contextmanager
        def server(*args):
            try:
                yield process
            finally:
                process.terminate()

        def expire(*args, progress, **kwargs):
            partial = {"status": "incomplete", "blocker": "evaluation_in_progress",
                       "expected_attempts": 9, "rows": [{"preview_valid": True,
                           "passed": True, "total_seconds": 2.0}]}
            partial["summary"] = runner.bench.summarize(partial["rows"], False)
            partial["report_sha256"] = runner.bench.digest(partial)
            progress(partial)
            raise runner.BudgetExpired()

        with patch.object(runner, "hardware_info", return_value={"system": "Linux", "machine": "x86_64", "cpu": "fixture",
                                                               "logical_cpus": 2, "physical_ram_bytes": 1024}), \
             patch.object(runner, "verify_grader"), patch.object(runner, "download"), \
             patch.object(runner, "extract_runtime", return_value=self.root / "llama-server"), \
             patch.object(runner.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"version 11115")), \
             patch.object(runner.bench, "file_digest", return_value="a" * 64), \
             patch.object(runner, "supervised_server", server), patch.object(runner, "wait_ready", return_value=1), \
             patch.object(runner.bench, "evaluate", side_effect=expire), \
             patch.object(runner.bench, "compare") as compare:
            session = runner.run(self.manifest_path, self.root / "work", self.root / "output", IMAGE)
        self.assertEqual(session["status"], "incomplete")
        self.assertIsNone(session["comparison"])
        self.assertEqual(session["session_budget_seconds"], runner.SESSION_SECONDS)
        self.assertEqual(process.terminate.call_count, 2)
        compare.assert_not_called()
        for row in session["models"]:
            self.assertEqual(row["status"], "incomplete")
            self.assertEqual(row["blocker"], "time_budget_exhausted")
            self.assertEqual(row["failure_stage"], "evaluating")
            report = json.loads((self.root / "output" / row["report_file"]).read_text())
            self.assertEqual(report["blocker"], "time_budget_exhausted")
            self.assertEqual(len(report["rows"]), 1)
            self.assertIsNone(report["summary"]["resolved_fraction"])
            self.assertEqual(report.pop("report_sha256"), runner.bench.digest(report))

    def test_incomplete_session_remains_a_failing_command(self):
        with patch.object(runner, "run", return_value={"status": "incomplete", "blocker": "time_budget_exhausted"}):
            self.assertEqual(runner.main(["--work-dir", "work", "--output-dir", "output", "--grader-image", IMAGE]), 2)


if __name__ == "__main__":
    unittest.main()
