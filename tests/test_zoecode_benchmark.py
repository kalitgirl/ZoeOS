"""Harness unit tests. Synthetic responses are NOT local-model benchmark scores."""
from copy import deepcopy
import io
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmarks.zoecode import evaluate as bench
from benchmarks.zoecode.sandbox import DockerGrader, SandboxUnavailable, bounded_run, equivalent
from benchmarks.zoecode import worker
from zoeos_integration.zoecode_model import LocalStructuredModel, ZoeCodeHostError

IMAGE = "sha256:" + "a" * 64
SOLUTIONS = {
    "clamp": "def solve(value, lower, upper):\n    if lower > upper:\n        raise ValueError('bounds')\n    return min(upper, max(lower, value))\n",
    "stable_unique": "def solve(values):\n    return list(dict.fromkeys(values))\n",
    "merge_counts": "def solve(left, right):\n    return {k: left.get(k, 0) + right.get(k, 0) for k in left.keys() | right.keys()}\n",
}


class FakeModel:
    timeout_seconds = 120.0
    last_observation = {}

    def health(self):
        return {"ok": True}

    def generate(self, stage, payload, schema):
        if stage == "prompt_to_spec":
            self.task_id = next(task["id"] for task in bench.read_json(bench.HERE / "tasks.json")["tasks"]
                                if task["prompt"] == payload["prompt"])
            return {"title": "Solve task", "goal": "Implement function", "acceptance_criteria": ["Correct result"],
                    "constraints": ["One file"], "out_of_scope": ["Dependencies"]}
        if stage == "change_plan":
            return {"summary": "Update function", "files": [{"path": "solution.py", "operation": "update",
                                                             "reason": "Implement contract"}], "test_ids": ["functional_cases"]}
        return {"summary": "Implemented function", "edits": [{"path": "solution.py", "operation": "update",
                "base_sha256": payload["files"][0]["sha256"], "content": SOLUTIONS[self.task_id]}]}


class FakeGrader:
    def preflight(self):
        pass

    def grade(self, content, task):
        return {"passed": content == SOLUTIONS[task["id"]], "reason": "mock_grader"}


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.weights = Path(self.temporary.name) / "fake.gguf"
        self.weights.write_bytes(b"synthetic test artifact, not model weights")
        self.profile = {"model_name": "test-only", "weights_sha256": bench.file_digest(self.weights),
                        "quantization": "fixture", "runtime_version": "fixture-v1",
                        "context_tokens": 4096, "hardware": "unit-test"}

    def run_eval(self, **kwargs):
        return bench.evaluate(self.profile, self.weights, IMAGE, repeats=2,
                              _model=kwargs.pop("model", FakeModel()),
                              _grader=kwargs.pop("grader", FakeGrader()), **kwargs)

    def test_full_pipeline_is_labelled_synthetic(self):
        report = self.run_eval()
        self.assertEqual(report["status"], "complete")
        self.assertEqual(report["summary"]["tasks_resolved"], 6)
        self.assertEqual(report["evidence_kind"], "synthetic_self_test")
        self.assertFalse(report["loaded_model_identity_verified"])
        self.assertIsNone(report["summary"]["peak_model_vram_bytes"])
        self.assertEqual(len(report["rows"][0]["calls"]), 3)
        self.assertNotIn("def solve", json.dumps(report))
        with self.assertRaisesRegex(ValueError, "real_endpoint"):
            bench.compare(report, report)

    def test_wrong_weights_block_before_inference(self):
        self.weights.write_bytes(b"changed")
        model = FakeModel()
        with patch.object(model, "generate") as generate:
            report = self.run_eval(model=model)
        generate.assert_not_called()
        self.assertEqual(report["status"], "blocked")
        self.assertFalse(report["weights_file_verified"])
        self.assertIsNone(report["summary"]["resolved_fraction"])

    def test_progress_is_sealed_unscored_and_detached_from_final_report(self):
        checkpoints = []

        def retain(partial):
            saved = deepcopy(partial)
            body = dict(saved)
            self.assertEqual(body.pop("report_sha256"), bench.digest(body))
            self.assertEqual(saved["status"], "incomplete")
            self.assertIsNone(saved["summary"]["resolved_fraction"])
            with self.assertRaisesRegex(ValueError, "complete_v1_report_required"):
                bench.validate_report(saved)
            checkpoints.append(saved)
            partial["rows"].clear()

        report = self.run_eval(progress=retain)
        self.assertEqual([p["summary"]["attempted"] for p in checkpoints],
                         [0] + [count for index in range(6) for count in (index, index + 1)] + [6])
        self.assertTrue(any(p["active_attempt"] is not None for p in checkpoints))
        self.assertEqual(report["status"], "complete")
        self.assertEqual(len(report["rows"]), 6)
        self.assertEqual(report["evidence_kind"], "synthetic_self_test")

    def test_interruption_retains_completed_attempts_without_a_score(self):
        class Interrupted(BaseException):
            pass

        model = FakeModel()
        original = model.generate
        calls = 0

        def generate(*args):
            nonlocal calls
            calls += 1
            if calls == 4:
                raise Interrupted()
            return original(*args)

        model.generate = generate
        checkpoints = []
        with self.assertRaises(Interrupted):
            self.run_eval(model=model, progress=checkpoints.append)
        partial = checkpoints[-1]
        self.assertEqual(len(partial["rows"]), 2)
        self.assertTrue(partial["rows"][0]["passed"])
        self.assertIsNone(partial["rows"][1]["passed"])
        self.assertEqual(partial["rows"][1]["failure_code"], "interrupted")
        self.assertIsNone(partial["summary"]["resolved_fraction"])
        self.assertEqual(partial["status"], "incomplete")

    def test_no_sandbox_never_falls_back_to_host(self):
        grader = FakeGrader()
        with patch.object(grader, "preflight", side_effect=SandboxUnavailable("missing")), \
             patch.object(grader, "grade") as grade:
            report = self.run_eval(grader=grader)
        grade.assert_not_called()
        self.assertEqual(report["status"], "blocked")

    def test_bad_schema_counts_all_attempts_as_failures(self):
        model = FakeModel()
        with patch.object(model, "generate", return_value={"untrusted": "data"}):
            report = self.run_eval(model=model)
        self.assertEqual(report["summary"]["attempted"], 6)
        self.assertEqual(report["summary"]["resolved_fraction"], 0)
        self.assertEqual(report["summary"]["valid_previews"], 0)

    def test_undeclared_path_never_reaches_grading(self):
        model, grader = FakeModel(), FakeGrader()
        original = model.generate

        def malicious(stage, payload, schema):
            result = original(stage, payload, schema)
            if stage == "change_plan":
                result["files"][0]["path"] = "../outside.py"
            return result

        with patch.object(model, "generate", side_effect=malicious), patch.object(grader, "grade") as grade:
            report = self.run_eval(model=model, grader=grader)
        grade.assert_not_called()
        self.assertEqual(report["summary"]["resolved_fraction"], 0)

    def test_grader_infrastructure_failure_is_not_model_failure(self):
        grader = FakeGrader()
        with patch.object(grader, "grade", side_effect=SandboxUnavailable("stopped")):
            report = self.run_eval(grader=grader)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(len(report["rows"]), 1)
        self.assertIsNone(report["summary"]["resolved_fraction"])

    def test_weights_drift_invalidates_report(self):
        grader = FakeGrader()
        original = grader.grade

        def changed(content, task):
            self.weights.write_bytes(b"changed during run")
            return original(content, task)

        with patch.object(grader, "grade", side_effect=changed):
            report = self.run_eval(grader=grader)
        self.assertEqual(report["blocker"], "weights_artifact_changed")
        self.assertIsNone(report["summary"]["resolved_fraction"])

    def comparison_fixture(self):
        report = self.run_eval()
        # Parser fixture only: changing the label is not a real measurement.
        report["evidence_kind"] = "local_model_endpoint"
        self.seal(report)
        return report

    @staticmethod
    def seal(report):
        report.pop("report_sha256", None)
        report["report_sha256"] = bench.digest(report)

    def test_comparison_detects_paired_regression(self):
        previous = self.comparison_fixture()
        current = deepcopy(previous)
        current["rows"][0]["passed"] = False
        current["summary"] = bench.summarize(current["rows"], True)
        self.seal(current)
        comparison = bench.compare(previous, current)
        self.assertEqual(comparison["regressions"], [{"task_id": "clamp", "repeat": 0}])
        self.assertFalse(comparison["codex_parity_established"])

    def test_different_settings_cannot_be_compared(self):
        previous = self.comparison_fixture()
        for key in ("suite_sha256", "source_sha256", "grader_image_id"):
            current = deepcopy(previous)
            current[key] = "changed"
            self.seal(current)
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "incomparable_runs"):
                bench.compare(previous, current)

    def test_tampering_or_forged_summary_rejected(self):
        previous = self.comparison_fixture()
        current = deepcopy(previous)
        current["summary"]["tasks_resolved"] = 100
        with self.assertRaisesRegex(ValueError, "checksum"):
            bench.compare(previous, current)
        self.seal(current)
        with self.assertRaisesRegex(ValueError, "summary"):
            bench.compare(previous, current)

    def test_duplicate_attempts_rejected(self):
        previous = self.comparison_fixture()
        current = deepcopy(previous)
        current["rows"][1] = deepcopy(current["rows"][0])
        self.seal(current)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            bench.compare(previous, current)

    def test_missing_attempt_id_rejected_even_with_resealed_summary(self):
        previous = self.comparison_fixture()
        current = deepcopy(previous)
        current["rows"][0]["task_id"] = "invented"
        self.seal(current)
        with self.assertRaisesRegex(ValueError, "missing_or_unexpected"):
            bench.compare(previous, current)

    def test_invalid_hash_binding_fails_before_grading(self):
        model = FakeModel()
        original = model.generate

        def wrong_hash(stage, payload, schema):
            result = original(stage, payload, schema)
            if stage == "implementation":
                result["edits"][0]["base_sha256"] = "0" * 64
            return result

        with patch.object(model, "generate", side_effect=wrong_hash):
            report = self.run_eval(model=model)
        self.assertEqual(report["summary"]["valid_previews"], 0)

    def test_incomplete_run_cannot_be_compared(self):
        report = self.comparison_fixture()
        report["status"] = "incomplete"
        self.seal(report)
        with self.assertRaisesRegex(ValueError, "complete_v1"):
            bench.compare(report, report)


class TransportTests(unittest.TestCase):
    def test_existing_defaults_and_explicit_benchmark_settings(self):
        for model in (LocalStructuredModel(), LocalStructuredModel(seed=7, max_tokens=32, temperature=0)):
            captured = {}

            def reply(req):
                captured.update(json.loads(req.data))
                return {"choices": [{"message": {"content": '{"answer": 42}'}, "finish_reason": "stop"}],
                        "usage": {"completion_tokens": 5, "prompt_tokens": 12, "bad": "secret"}}

            with patch.object(model, "_open_json", side_effect=reply):
                self.assertEqual(model.generate("test", {}, {}), {"answer": 42})
            self.assertEqual(captured["temperature"], model.temperature)
            if model.seed is None:
                self.assertNotIn("seed", captured)
                self.assertNotIn("max_tokens", captured)
            else:
                self.assertEqual(captured["seed"], 7)
                self.assertEqual(captured["max_tokens"], 32)
            self.assertEqual(model.last_observation["usage_reported_by_server"], {"completion_tokens": 5, "prompt_tokens": 12})

    def test_nonlocal_endpoints_and_invalid_settings_rejected(self):
        for endpoint in ("http://example.com:8089/", "http://localhost:8089/", "https://127.0.0.1:8089/",
                         "http://127.0.0.1:8089/?token=secret", "http://u:p@127.0.0.1:8089/",
                         "http://127.0.0.1:invalid/", "http://127.0.0.1:70000/"):
            with self.subTest(endpoint=endpoint), self.assertRaises(ZoeCodeHostError):
                LocalStructuredModel(endpoint)
        for settings in ({"seed": True}, {"max_tokens": 0}, {"temperature": float("nan")}, {"timeout_seconds": float("inf")}):
            with self.subTest(settings=settings), self.assertRaises(ZoeCodeHostError):
                LocalStructuredModel(**settings)

    def test_real_loopback_transport_no_auth(self):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                seen.append((dict(self.headers), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"choices":[{"message":{"content":"{\\"ok\\":true}"}}]}')

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                model = LocalStructuredModel(f"http://127.0.0.1:{server.server_port}/v1/chat/completions")
                self.assertEqual(model.generate("smoke", {}, {}), {"ok": True})
            finally:
                server.shutdown()
                thread.join()
        self.assertFalse(any(k.lower() == "authorization" for k in seen[0][0]))


class SandboxTests(unittest.TestCase):
    def test_numeric_equivalence_without_boolean_or_nan_confusion(self):
        self.assertTrue(equivalent({"value": 5.0}, {"value": 5}))
        self.assertFalse(equivalent({"value": True}, {"value": 1}))
        self.assertFalse(equivalent({"value": float("nan")}, {"value": 1}))
        self.assertFalse(equivalent({"value": 10 ** 1000}, {"value": 1}))
        self.assertFalse(equivalent({"value": [1, 2]}, {"value": [2, 1]}))

    def test_worker_observation_protocol_with_trusted_functions(self):
        # Stub the loader; do not import generated code into the host interpreter.
        def identity(value):
            return value

        def mutate(values):
            values.append("changed")
            return values

        def raises(value):
            raise ValueError("known fixture")

        for function, args, outcome, unchanged in (
            (identity, [9], {"value": 9}, True),
            (mutate, [[]], {"value": ["changed"]}, False),
            (raises, [1], {"error": "ValueError"}, True),
        ):
            stdout = io.StringIO()
            spec = SimpleNamespace(loader=SimpleNamespace(exec_module=lambda module: None))
            with patch.object(worker.importlib.util, "spec_from_file_location", return_value=spec), \
                 patch.object(worker.importlib.util, "module_from_spec", return_value=SimpleNamespace(solve=function)), \
                 patch.object(worker.sys, "stdin", io.StringIO(json.dumps([{"args": args}]))), \
                 patch.object(worker.sys, "stdout", stdout):
                worker.main()
            self.assertEqual(json.loads(stdout.getvalue()), [{"outcome": outcome, "inputs_unchanged": unchanged}])

    def test_digest_required(self):
        with self.assertRaises(ValueError):
            DockerGrader("python:latest")

    def test_sandbox_command_never_mounts_repo_or_socket(self):
        grader = DockerGrader(IMAGE)
        grader.docker = "docker"
        argv = grader.command(Path("/tmp/zoecode-example"), "zoecode-eval-test")
        for flag in ("--network=none", "--read-only", "--cap-drop=ALL", "--pull=never", "--memory=128m"):
            self.assertIn(flag, argv)
        self.assertNotIn("docker.sock", " ".join(argv))
        self.assertTrue(all("readonly" in argv[i + 1] for i, arg in enumerate(argv) if arg == "--mount"))

    def test_grader_compares_external_expectations_and_missing_output_fails(self):
        grader = DockerGrader(IMAGE)
        grader.docker = "docker"
        task = {"cases": [{"args": [1], "expected": {"value": 99}}]}
        for output, expected_pass in ((b'[{"outcome":{"value":99},"inputs_unchanged":true}]', True),
                                      (b"", False), (b'[{"outcome":{"value":true},"inputs_unchanged":true}]', False)):
            results = [{"returncode": 0, "output": output, "timed_out": False, "output_limit": False},
                       {"returncode": 0, "output": b"", "timed_out": False, "output_limit": False}]
            with patch("benchmarks.zoecode.sandbox.bounded_run", side_effect=results) as run:
                result = grader.grade("# synthetic candidate", task)
            self.assertEqual(result["passed"], expected_pass)
            self.assertEqual(json.loads(run.call_args_list[0].kwargs["data"]), [{"args": [1]}])

    def test_timeout_removes_container_and_cleanup_failure_blocks(self):
        grader = DockerGrader(IMAGE)
        grader.docker = "docker"
        task = {"cases": [{"args": [1], "expected": {"value": 1}}]}
        timeout = {"returncode": -9, "output": b"", "timed_out": True, "output_limit": False}
        cleanup = {"returncode": 0, "output": b"", "timed_out": False, "output_limit": False}
        with patch("benchmarks.zoecode.sandbox.bounded_run", side_effect=[timeout, cleanup]) as run:
            result = grader.grade("# fixture", task)
        self.assertEqual(result["reason"], "time_limit")
        self.assertEqual(run.call_args_list[1].args[0][:3], ["docker", "rm", "-f"])
        cleanup["returncode"] = 1
        with patch("benchmarks.zoecode.sandbox.bounded_run", side_effect=[timeout, cleanup]):
            with self.assertRaisesRegex(SandboxUnavailable, "cleanup_unconfirmed"):
                grader.grade("# fixture", task)

    def test_bounded_runner_times_out_and_caps_output(self):
        # Trusted fixed scripts only; generated code never executes on the host.
        timed = bounded_run([sys.executable, "-c", "import time; time.sleep(2)"], timeout=.03)
        self.assertTrue(timed["timed_out"])
        large = bounded_run([sys.executable, "-c", "print('x' * 100000)"], max_output=1024)
        self.assertTrue(large["output_limit"])
        self.assertEqual(len(large["output"]), 1024)

    def test_truncated_or_timed_out_preflight_is_not_valid_evidence(self):
        grader = DockerGrader(IMAGE)
        grader.docker = "docker"
        for flag in ("timed_out", "output_limit"):
            result = {"returncode": 0, "output": IMAGE.encode(), "timed_out": False, "output_limit": False}
            result[flag] = True
            with self.subTest(flag=flag), patch("benchmarks.zoecode.sandbox.bounded_run", return_value=result), \
                 patch.object(grader, "grade") as grade:
                with self.assertRaisesRegex(SandboxUnavailable, "image_unavailable"):
                    grader.preflight()
                grade.assert_not_called()

    def test_partial_cleanup_message_does_not_prove_container_removed(self):
        grader = DockerGrader(IMAGE)
        grader.docker = "docker"
        task = {"cases": [{"args": [1], "expected": {"value": 1}}]}
        result = {"returncode": 0, "output": b"", "timed_out": False, "output_limit": False}
        for flag in ("timed_out", "output_limit"):
            cleanup = {**result, "returncode": 1, "output": b"No such container", flag: True}
            with self.subTest(flag=flag), patch("benchmarks.zoecode.sandbox.bounded_run", side_effect=[result, cleanup]):
                with self.assertRaisesRegex(SandboxUnavailable, "cleanup_unconfirmed"):
                    grader.grade("# fixture", task)


if __name__ == "__main__":
    unittest.main()
