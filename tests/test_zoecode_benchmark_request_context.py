"""Original-request propagation through the real coordinator and model transport.

HTTP replies are synthetic fixtures, never evidence of model performance.
"""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from benchmarks.zoecode import evaluate as bench
from zoeos_integration.zoecode_model import LocalStructuredModel, request_context
from test_zoecode_benchmark import FakeModel


def reply(value):
    return {"choices": [{"message": {"content": json.dumps(value)}, "finish_reason": "stop"}]}


class RequestContextTests(unittest.TestCase):
    def setUp(self):
        self.model = LocalStructuredModel()
        self.requests = []

    def observe(self, req):
        body = json.loads(req.data)
        self.requests.append(body)
        return reply({"fixture": True})

    def inputs(self):
        return [json.loads(r["messages"][1]["content"])["input"] for r in self.requests]

    def test_original_wording_reaches_later_stages_without_mutating_payload_or_schema(self):
        original = 'Preserve order, empty strings and case. "Quoted"\nSecond line.'
        payload, schema = {"spec": {"goal": "lossy summary"}}, {"type": "object"}
        expected_payload, expected_schema = deepcopy(payload), deepcopy(schema)
        with patch.object(self.model, "_open_json", side_effect=self.observe), request_context(original):
            for stage in ("prompt_to_spec", "change_plan", "implementation"):
                self.model.generate(stage, payload, schema)
        self.assertNotIn("original_request", self.inputs()[0])
        for data in self.inputs()[1:]:
            self.assertEqual(data["original_request"], original)
        self.assertEqual(payload, expected_payload)
        self.assertEqual(schema, expected_schema)
        for body in self.requests:
            self.assertEqual(body["response_format"]["json_schema"]["schema"], expected_schema)

    def test_nested_context_and_exception_restore_previous_request(self):
        with patch.object(self.model, "_open_json", side_effect=self.observe):
            with request_context("outer"):
                self.model.generate("change_plan", {}, {})
                try:
                    with request_context("inner"):
                        self.model.generate("implementation", {}, {})
                        raise RuntimeError("fixture interruption")
                except RuntimeError:
                    pass
                self.model.generate("implementation", {}, {})
            self.model.generate("implementation", {}, {})
        self.assertEqual([v.get("original_request") for v in self.inputs()], ["outer", "inner", "outer", None])

    def test_concurrent_previews_cannot_share_request_wording(self):
        barrier = threading.Barrier(2)
        observed, errors = {}, []
        lock = threading.Lock()

        def run(label):
            try:
                model = LocalStructuredModel()
                def capture(req):
                    body = json.loads(req.data)
                    data = json.loads(body["messages"][1]["content"])["input"]
                    with lock:
                        observed[label] = data["original_request"]
                    return reply({})
                with request_context(label), patch.object(model, "_open_json", side_effect=capture):
                    barrier.wait(timeout=5)
                    model.generate("implementation", {}, {})
            except BaseException as exc:
                errors.append(exc)

        threads = [threading.Thread(target=run, args=(label,)) for label in ("first request", "second request")]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=6)
            self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(observed, {"first request": "first request", "second request": "second request"})
        with patch.object(self.model, "_open_json", side_effect=self.observe):
            self.model.generate("implementation", {}, {})
        self.assertNotIn("original_request", self.inputs()[-1])

    def preview_fixture(self, *, unchanged=False, incorrect_hash=False):
        coding, _ = bench.load_coding()
        task = bench.read_json(bench.HERE / "tasks.json")["tasks"][1]
        fake = FakeModel()
        requests = []
        def capture(req):
            body = json.loads(req.data)
            data = json.loads(body["messages"][1]["content"])
            requests.append(data)
            output = fake.generate(data["stage"], data["input"], {})
            if data["stage"] == "implementation":
                if unchanged:
                    output["edits"][0]["content"] = task["source"]
                if incorrect_hash:
                    output["edits"][0]["base_sha256"] = "0" * 64
            return reply(output)
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "solution.py"
            target.write_text(task["source"])
            coordinator = coding.CodingPreviewCoordinator(temporary, self.model.generate, trusted_tests=bench.REGISTRY)
            with patch.object(self.model, "_open_json", side_effect=capture), request_context(task["prompt"]):
                if unchanged or incorrect_hash:
                    expected = "no_effective_change" if unchanged else "implementation_base_sha256_mismatch"
                    with self.assertRaisesRegex(coding.CodingPreviewError, expected):
                        coordinator.preview(task["prompt"], declared_paths=["solution.py"])
                else:
                    result = coordinator.preview(task["prompt"], declared_paths=["solution.py"])
                    self.assertEqual(result["proposed_edits"][0]["path"], "solution.py")
            self.assertEqual(target.read_text(), task["source"])
        return task, requests

    def test_original_request_survives_a_lossy_spec_in_the_real_coordinator(self):
        task, requests = self.preview_fixture()
        self.assertEqual([r["stage"] for r in requests], ["prompt_to_spec", "change_plan", "implementation"])
        for request in requests[1:]:
            self.assertEqual(request["input"]["original_request"], task["prompt"])
            self.assertEqual(request["input"]["spec"]["goal"], "Implement function")

    def test_unchanged_file_still_fails_instead_of_becoming_a_success(self):
        self.preview_fixture(unchanged=True)

    def test_incorrect_hash_is_still_rejected_after_request_propagation(self):
        self.preview_fixture(incorrect_hash=True)


if __name__ == "__main__":
    unittest.main()
