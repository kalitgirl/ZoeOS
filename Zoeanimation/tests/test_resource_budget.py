"""Synthetic resource budgets; no real model performance is asserted."""
import unittest
from dataclasses import replace
from Zoeanimation.resource_budget import Budget, Configuration, Inventory, inspect_resources


class ResourceBudgetTests(unittest.TestCase):
    def setUp(self):
        self.request = Configuration("test", "revision-1", "cuda", "fp16", 640, 480, 49, "none")
        self.budget = Budget(self.request, "synthetic fixture", 100, 200, 300, 400)
        self.inventory = Inventory("cuda", frozenset({"fp16"}), 100, 200, 700)

    def check(self, request=None, budget=None, inventory=None):
        return inspect_resources(request or self.request, budget or self.budget,
                                 inventory or self.inventory)

    def test_exact_capacity_is_advisory(self):
        result = self.check()
        self.assertEqual(result["status"], "passed")
        self.assertFalse(result["generation_ready"])
        self.assertFalse(result["state_modified"])

    def test_insufficient_resources(self):
        for field, amount in (("free_vram_bytes", 99), ("free_ram_bytes", 199),
                              ("free_storage_bytes", 699)):
            with self.subTest(field=field):
                self.assertEqual(self.check(inventory=replace(self.inventory, **{field: amount}))["status"], "blocked")

    def test_unknown_inventory(self):
        for field in ("free_vram_bytes", "free_ram_bytes", "free_storage_bytes",
                      "backend", "precisions"):
            with self.subTest(field=field):
                self.assertEqual(self.check(inventory=replace(self.inventory, **{field: None}))["status"], "needs_validation")

    def test_invalid_inventory(self):
        for value in (True, -1, 1.5, float("nan"), float("inf")):
            with self.subTest(value=value):
                self.assertEqual(self.check(inventory=replace(self.inventory, free_ram_bytes=value))["status"], "blocked")

    def test_backend_and_precision(self):
        self.assertEqual(self.check(inventory=replace(self.inventory, backend="cpu"))["status"], "blocked")
        self.assertEqual(self.check(inventory=replace(self.inventory, precisions=frozenset({"bf16"})))["status"], "blocked")

    def test_budget_must_match_exact_configuration(self):
        for field, value in (("model_revision", "revision-2"), ("width", 1280),
                             ("height", 720), ("frames", 97), ("offload", "cpu")):
            with self.subTest(field=field):
                self.assertEqual(self.check(request=replace(self.request, **{field: value}))["status"], "needs_validation")

    def test_missing_budget(self):
        self.assertEqual(inspect_resources(self.request, None, self.inventory)["status"], "needs_validation")

    def test_bad_budget(self):
        for field, value in (("evidence", ""), ("ram_bytes", 0), ("vram_bytes", 0),
                             ("missing_weights_bytes", -1), ("working_bytes", True)):
            with self.subTest(field=field):
                self.assertEqual(self.check(budget=replace(self.budget, **{field: value}))["status"], "blocked")


class CombinedPreflightTests(unittest.TestCase):
    setUp = ResourceBudgetTests.setUp
    def test_combined_status_precedence(self):
        from unittest.mock import patch
        from Zoeanimation.preflight import PreflightReport, inspect_generation_configuration

        for dependency_status in ("passed", "blocked", "needs_setup", "needs_validation"):
            for resource_status, inventory in (
                ("passed", self.inventory),
                ("blocked", replace(self.inventory, free_ram_bytes=0)),
                ("needs_validation", replace(self.inventory, free_ram_bytes=None)),
            ):
                with self.subTest(dependency=dependency_status, resources=resource_status):
                    dependency = PreflightReport(
                        self.request.adapter, dependency_status, (), None, None, "injected_inventory"
                    )
                    with patch("Zoeanimation.preflight.inspect_environment", return_value=dependency) as probe:
                        report = inspect_generation_configuration(self.request, self.budget, inventory)
                    probe.assert_called_once()
                    expected = next(
                        (s for s in ("blocked", "needs_setup", "needs_validation")
                         if s in (dependency_status, resource_status)),
                        "passed",
                    )
                    self.assertEqual(report["status"], expected)
                    self.assertEqual(report["dependency"]["status"], dependency_status)
                    self.assertEqual(report["resources"]["status"], resource_status)
                    self.assertFalse(report["generation_ready"])
                    self.assertFalse(report["state_modified"])
                    self.assertEqual(report["configuration"]["model_revision"], self.request.model_revision)
                    self.assertIn("model_specific_licence_and_provenance", report["not_verified"])


if __name__ == "__main__":
    unittest.main()
