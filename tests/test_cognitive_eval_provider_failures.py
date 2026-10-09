"""Provider-boundary regressions using the real evaluator and mocked HTTP only."""
from __future__ import annotations

from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from benchmarks.cognitive_eval import evaluate as ev
from zoeos_integration.cognitive_transport import OpenAIResponsesTransport


class CognitiveEvalProviderFailureTests(unittest.TestCase):
    API_KEY = "synthetic-provider-test-marker"
    SUITE = {
        "suite_id": "offline-provider-boundary",
        "tasks": [{
            "id": "arithmetic",
            "prompt": "Calculate 5 + 7.",
            "rubric": {"contains_all": ["12"]},
        }],
    }
    PROFILES = {
        "pricing_basis": {"source": "offline-fixture"},
        "profiles": [{
            "id": "fixture",
            "model": "gpt-6-luna",
            "reasoning_effort": "low",
            "verbosity": "low",
            "max_output_tokens": 1200,
            "pricing": {"input": 1.0, "cached_input": 0.1, "cache_write": 1.25, "output": 5.0},
        }],
    }

    @staticmethod
    def response_body():
        return {
            "id": "resp_fixture",
            "model": "gpt-6-luna",
            "status": "completed",
            "error": None,
            "output": [{"type": "message", "content": [{"type": "output_text", "text": "12"}]}],
            "usage": {
                "input_tokens": 10,
                "input_tokens_details": {"cached_tokens": 3, "cache_write_tokens": 0},
                "output_tokens": 2,
                "output_tokens_details": {"reasoning_tokens": 1},
                "total_tokens": 12,
            },
        }

    def run_cli(self, body=None, *, exception=None, raw_body=None):
        # Provider tests exercise transport failures independently of pricing
        # verification dates and the production profile's current rates.
        pricing_proof = {
            "schema_version": 1,
            "verified_date": "2026-10-09",
            "source": "offline-fixture",
            "rates": {
                profile["model"]: profile["pricing"]
                for profile in self.PROFILES["profiles"]
            },
        }
        with TemporaryDirectory() as directory:
            target = Path(directory) / "report.json"
            stdout = StringIO()
            with patch.dict(os.environ, {
                "OPENAI_API_KEY": self.API_KEY,
                "ZOEOS_ALLOW_PAID_MODEL_EVAL": "1",
                "ZOEOS_OPENAI_BASE_URL": "https://example.invalid/v1",
                "GITHUB_ACTIONS": "false",
            }, clear=True), \
                 patch.object(ev, "load_suite", return_value=self.SUITE), \
                 patch.object(ev, "load_profiles", return_value=self.PROFILES), \
                 patch.object(ev, "_live_pricing_proof", return_value=pricing_proof), \
                 patch("zoeos_integration.cognitive_transport.request.urlopen") as urlopen, \
                 redirect_stdout(stdout):
                if exception is not None:
                    urlopen.side_effect = exception
                else:
                    urlopen.return_value.__enter__.return_value.read.return_value = (
                        raw_body if raw_body is not None else json.dumps(body).encode("utf-8")
                    )
                exit_code = ev.main([
                    "live", "--profile", "fixture", "--confirm-paid", "--out", str(target),
                ])
                self.assertEqual(urlopen.call_count, 1)
                self.assertEqual(urlopen.call_args.args[0].full_url, "https://example.invalid/v1/responses")
            self.assertTrue(target.exists())
            report_text = target.read_text(encoding="utf-8")
            return exit_code, json.loads(report_text), stdout.getvalue(), report_text

    def assert_failure_report(self, result, error_code):
        exit_code, report, stdout, report_text = result
        self.assertEqual(exit_code, 1)
        self.assertEqual(report["summary"]["provider_failures"], 1)
        self.assertEqual(report["summary"]["passed"], 0)
        self.assertEqual(report["summary"]["mean_quality_score"], 0.0)
        self.assertEqual(report["records"][0]["provider_error"], error_code)
        self.assertFalse(json.loads(stdout)["ok"])
        self.assertNotIn(self.API_KEY, stdout)
        self.assertNotIn(self.API_KEY, report_text)
        self.assertGreaterEqual(report["records"][0]["metrics"]["latency_ms"], 0)

    def test_completed_response_preserves_output_and_token_accounting(self):
        exit_code, report, stdout, _ = self.run_cli(self.response_body())
        self.assertEqual(exit_code, 0)
        self.assertEqual(report["summary"]["provider_failures"], 0)
        self.assertEqual(report["summary"]["passed"], 1)
        row = report["records"][0]
        self.assertEqual(row["output"], "12")
        self.assertEqual(row["response_id"], "resp_fixture")
        self.assertEqual(row["metrics"]["cached_input_tokens"], 3)
        self.assertEqual(row["metrics"]["reasoning_tokens"], 1)
        self.assertEqual(row["usage"]["total_tokens"], 12)
        self.assertTrue(json.loads(stdout)["ok"])

    def test_missing_status_compatible_response_still_succeeds(self):
        body = self.response_body()
        del body["status"]
        body["output_text"] = "12"
        self.assertEqual(self.run_cli(body)[0], 0)

    def test_unsuccessful_status_cannot_receive_credit_for_partial_output(self):
        for status, error_code in (
            ("failed", "provider_response_failed"),
            ("incomplete", "provider_response_incomplete"),
            ("cancelled", "provider_response_cancelled"),
            ("queued", "provider_response_not_completed"),
            ("in_progress", "provider_response_not_completed"),
        ):
            with self.subTest(status=status):
                body = self.response_body()
                body["status"] = status
                body["output_text"] = "12 " + self.API_KEY
                body["error"] = {"message": self.API_KEY}
                result = self.run_cli(body)
                self.assert_failure_report(result, error_code)
                row = result[1]["records"][0]
                self.assertEqual(row["response_id"], "resp_fixture")
                self.assertEqual(row["usage"]["total_tokens"], 12)
                self.assertEqual(row["metrics"]["input_tokens"], 10)

    def test_error_payload_cannot_receive_credit_for_returned_text(self):
        for error_payload in ({"message": self.API_KEY}, {}, "", False):
            with self.subTest(error_payload=error_payload):
                body = self.response_body()
                body["error"] = error_payload
                self.assert_failure_report(self.run_cli(body), "provider_response_error")

    def test_malformed_response_objects_and_output_are_reported_safely(self):
        bodies = [None, [], "unexpected response", 1]
        for output in ({}, 1, [None], [{"content": 1}], [{"content": {}}],
                       [{"content": [None]}], [{"content": [{"text": 12}]}]):
            bodies.append({**self.response_body(), "output": output})
        bodies.append({**self.response_body(), "output_text": 12})
        bodies.append({**self.response_body(), "output_text": "12", "output": {}})
        for body in bodies:
            with self.subTest(body=body):
                self.assert_failure_report(self.run_cli(body), "provider_invalid_response")

    def test_invalid_status_is_reported_safely(self):
        for status in ([], {}, 1, "unrecognized"):
            with self.subTest(status=status):
                body = self.response_body()
                body["status"] = status
                self.assert_failure_report(self.run_cli(body), "provider_invalid_response")

    def test_empty_completed_response_is_reported_safely(self):
        body = self.response_body()
        body["output"] = []
        self.assert_failure_report(self.run_cli(body), "provider_returned_no_text")

    def test_http_errors_do_not_copy_response_bodies_into_artifacts(self):
        error_body = json.dumps({"error": {"message": self.API_KEY}}).encode("utf-8")
        error_stream = BytesIO(error_body)
        exception = HTTPError(
            "https://example.invalid/" + self.API_KEY,
            401, self.API_KEY, {}, error_stream,
        )
        self.assert_failure_report(self.run_cli(exception=exception), "provider_http_error:401")
        self.assertTrue(error_stream.closed)

    def test_network_errors_do_not_copy_exception_details_into_artifacts(self):
        for exception in (URLError(self.API_KEY), RuntimeError(self.API_KEY)):
            with self.subTest(exception_type=type(exception).__name__):
                self.assert_failure_report(
                    self.run_cli(exception=exception), "provider_error:transport_failure",
                )

    def test_invalid_json_and_encoding_are_reported_without_raw_details(self):
        for raw_body in (self.API_KEY.encode("utf-8"), b"\xff"):
            with self.subTest(raw_body=raw_body):
                self.assert_failure_report(self.run_cli(raw_body=raw_body), "provider_invalid_response")

    def test_only_safe_response_metadata_is_retained(self):
        body = self.response_body()
        body["model"] = self.API_KEY
        body["id"] = {"private": self.API_KEY}
        body["usage"]["private"] = self.API_KEY
        body["usage"]["input_tokens_details"]["private"] = self.API_KEY
        exit_code, report, _, report_text = self.run_cli(body)
        self.assertEqual(exit_code, 0)
        row = report["records"][0]
        self.assertEqual(row["model"], "gpt-6-luna")
        self.assertIsNone(row["response_id"])
        self.assertNotIn("private", row["usage"])
        self.assertNotIn(self.API_KEY, report_text)
        self.assertEqual(row["metrics"]["total_tokens"], 12)

    def test_invalid_request_url_is_a_safe_failure_without_network_access(self):
        transport = OpenAIResponsesTransport(api_key=self.API_KEY, base_url=self.API_KEY)
        with patch("zoeos_integration.cognitive_transport.request.urlopen") as urlopen:
            reply = transport.generate([{"role": "user", "content": "Hello"}], instructions="Fixture")
        urlopen.assert_not_called()
        self.assertFalse(reply.ok)
        self.assertNotIn(self.API_KEY, json.dumps(reply.to_dict()))


if __name__ == "__main__":
    unittest.main()
