import unittest
from dataclasses import replace

from Zoeanimation.model_performance import Environment, ModelMeasurement, inspect_measurement
from Zoeanimation.resource_budget import Configuration


class ModelPerformanceTests(unittest.TestCase):
    def setUp(self):
        self.config = Configuration("fixture", "rev1", "cpu", "fp32", 64, 64, 8, "none")
        self.env = Environment("host1", "runtime1", "a" * 64)
        self.record = ModelMeasurement(self.config, self.env, "actual_animation_run", "b" * 64, 12.5)

    def check(self, record):
        return inspect_measurement(self.config, self.env, record)

    def test_exact_match_is_advisory(self):
        result = self.check(self.record)
        self.assertEqual(result["status"], "matched")
        for key in ("provenance_verified", "quality_verified", "generation_ready", "state_modified"):
            self.assertFalse(result[key])
        self.assertIsNone(result["measurement"]["peak_ram_bytes"])

    def test_synthetic_or_missing_evidence(self):
        for record in (None, replace(self.record, scope="synthetic_square_matmul")):
            self.assertEqual(self.check(record)["status"], "needs_validation")

    def test_configuration_identity(self):
        for field, value in (("model_revision", "rev2"), ("precision", "bf16"),
                             ("quantization", "int8"), ("frames", 16), ("offload", "cpu")):
            record = replace(self.record, configuration=replace(self.config, **{field: value}))
            self.assertIn("configuration_mismatch", self.check(record)["reasons"])

    def test_environment_identity(self):
        for field, value in (("hardware_id", "host2"), ("runtime_id", "runtime2"),
                             ("workload_sha256", "c" * 64)):
            record = replace(self.record, environment=replace(self.env, **{field: value}))
            self.assertIn("environment_mismatch", self.check(record)["reasons"])

    def test_invalid_metrics(self):
        for field, value in (("elapsed_seconds", float("nan")), ("elapsed_seconds", True),
                             ("elapsed_seconds", 0), ("peak_ram_bytes", -1),
                             ("peak_vram_bytes", True), ("artifact_sha256", "invalid")):
            self.assertEqual(self.check(replace(self.record, **{field: value}))["status"], "needs_validation")

    def test_invalid_environment(self):
        env = replace(self.env, workload_sha256="")
        result = inspect_measurement(self.config, env, replace(self.record, environment=env))
        self.assertIn("invalid_environment_identity", result["reasons"])
