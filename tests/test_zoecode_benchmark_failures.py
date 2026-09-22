"""Failure attribution and bounded local transport; no model scores are produced."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmarks.zoecode import evaluate as bench
from zoeos_integration.zoecode_model import (
    LocalModelResponseError, LocalModelUnavailable, LocalStructuredModel,
)


class FixtureGrader:
    def preflight(self):
        pass

    def grade(self, content, task):
        raise AssertionError("Invalid/unavailable generation must not reach grading")


class FailingModel:
    timeout_seconds = 1
    last_observation = {}

    def __init__(self, action):
        self.action = action

    def health(self):
        return {"ok": True}

    def generate(self, *args):
        return self.action()


class FailureAttributionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.weights = Path(temporary.name) / "fixture.gguf"
        self.weights.write_bytes(b"unit test artifact; not model weights")
        self.profile = {"model_name": "fixture", "weights_sha256": bench.file_digest(self.weights),
                        "quantization": "fixture", "runtime_version": "fixture",
                        "context_tokens": 4096, "hardware": "unit-test"}

    def run_model(self, action):
        return bench.evaluate(self.profile, self.weights, "sha256:" + "a" * 64,
                              repeats=2, _model=FailingModel(action), _grader=FixtureGrader())

    def test_service_loss_after_health_produces_incomplete_report(self):
        def unavailable():
            raise LocalModelUnavailable("local_model_unavailable:ConnectionRefusedError")

        report = self.run_model(unavailable)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["blocker"], "local_model_unavailable")
        self.assertEqual(report["summary"]["attempted"], 1)
        self.assertIsNone(report["rows"][0]["passed"])
        self.assertIsNone(report["summary"]["resolved_fraction"])
        self.assertEqual(report["evidence_kind"], "synthetic_self_test")

    def test_malformed_model_response_stays_in_failure_denominator(self):
        def malformed():
            raise LocalModelResponseError("local_model_content_invalid_json")

        report = self.run_model(malformed)
        self.assertEqual(report["status"], "complete")
        self.assertEqual(report["summary"]["attempted"], report["expected_attempts"])
        self.assertEqual(report["summary"]["resolved_fraction"], 0)
        self.assertTrue(all(row["passed"] is False for row in report["rows"]))

    def test_disappearing_artifact_preserves_incomplete_report(self):
        def remove_weights():
            self.weights.unlink(missing_ok=True)
            return {}

        report = self.run_model(remove_weights)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["blocker"], "evaluation_artifact_unavailable")
        self.assertEqual(report["summary"]["attempted"], report["expected_attempts"])
        self.assertIsNone(report["summary"]["resolved_fraction"])
        body = dict(report)
        checksum = body.pop("report_sha256")
        self.assertEqual(checksum, bench.digest(body))


@contextmanager
def endpoint(mode):
    stopped = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.answer()

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            self.answer()

        def answer(self):
            try:
                if mode == "slow_headers":
                    self.wfile.write(b"HTTP/1.0 200 OK\r\nX-Slow: ")
                else:
                    status = 503 if mode == "unavailable" else 302 if mode == "redirect" else 200
                    self.send_response(status)
                    if mode == "redirect":
                        self.send_header("Location", "http://127.0.0.1:1/never-follow")
                    self.end_headers()
                if mode.startswith("slow_"):
                    for _ in range(40):
                        self.wfile.write(b" ")
                        self.wfile.flush()
                        if stopped.wait(.1):
                            break
                elif mode == "bad_health":
                    self.wfile.write(json.dumps({"status": []}).encode())
                else:
                    self.wfile.write(b"{")
            except (BrokenPipeError, ConnectionResetError):
                pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1/chat/completions"
        finally:
            stopped.set()
            server.shutdown()
            thread.join(timeout=2)


class DeadlineTransportTests(unittest.TestCase):
    def test_trickled_headers_and_body_obey_total_request_deadline(self):
        for mode in ("slow_headers", "slow_body"):
            with self.subTest(mode=mode), endpoint(mode) as url:
                model = LocalStructuredModel(url, timeout_seconds=1)
                started = time.monotonic()
                with self.assertRaises(LocalModelUnavailable):
                    model.generate("test", {}, {})
                self.assertLess(time.monotonic() - started, 1.8)

    def test_http_errors_and_redirects_are_endpoint_failures(self):
        for mode, code in (("unavailable", "503"), ("redirect", "302")):
            with self.subTest(mode=mode), endpoint(mode) as url:
                model = LocalStructuredModel(url, timeout_seconds=1)
                with self.assertRaisesRegex(LocalModelUnavailable, "local_model_http_error:" + code):
                    model.generate("test", {}, {})

    def test_invalid_json_is_response_failure(self):
        with endpoint("invalid_json") as url:
            with self.assertRaises(LocalModelResponseError):
                LocalStructuredModel(url).generate("test", {}, {})

    def test_malformed_health_is_not_ready(self):
        with endpoint("bad_health") as url:
            self.assertFalse(LocalStructuredModel(url).health()["ok"])


if __name__ == "__main__":
    unittest.main()
