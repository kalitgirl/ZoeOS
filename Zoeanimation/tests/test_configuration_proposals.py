import json
import unittest
from dataclasses import replace

from Zoeanimation.resource_budget import (
    Budget, Configuration, Inventory, propose_configurations, inspect_resources,
)


class ConfigurationProposalTests(unittest.TestCase):
    def setUp(self):
        self.request = Configuration("test", "rev1", "cuda", "fp16", 1280, 720, 97, "none")
        self.original = Budget(self.request, "synthetic", 100, 200, 300, 400)
        self.inventory = Inventory("cuda", frozenset({"fp16", "bf16"}), 99, 200, 700)
        self.smaller = replace(self.request, width=640, height=480, frames=49)
        self.alternative = replace(self.original, configuration=self.smaller, vram_bytes=80)

    def test_preserve_exact_request_if_budget_passes(self):
        report = propose_configurations(self.request, (self.original, self.alternative),
                                        replace(self.inventory, free_vram_bytes=100))
        self.assertEqual(report["status"], "requested_budget_passed")
        self.assertEqual(report["alternatives"], [])
        self.assertIsNone(report["applied_configuration"])

    def test_smaller_configuration_requires_approval(self):
        report = propose_configurations(self.request, (self.original, self.alternative), self.inventory)
        self.assertEqual(report["status"], "approval_required")
        choice, = report["alternatives"]
        self.assertTrue(choice["approval_required"])
        self.assertEqual(set(choice["changes"]), {"width", "height", "frames"})
        self.assertIsNone(report["applied_configuration"])
        self.assertFalse(report["generation_ready"])
        self.assertFalse(report["state_modified"])
        json.dumps(report)

    def test_precision_quantization_and_offload_require_exact_budgets(self):
        configuration = replace(self.request, precision="bf16", quantization="int8", offload="cpu")
        budget = replace(self.original, configuration=configuration, vram_bytes=80)
        report = propose_configurations(self.request, (self.original, budget), self.inventory)
        self.assertEqual(set(report["alternatives"][0]["changes"]),
                         {"precision", "quantization", "offload"})
        self.assertEqual(inspect_resources(configuration, self.original, self.inventory)["status"],
                         "needs_validation")

    def test_no_implicit_model_or_backend_switch(self):
        for field, value in (("adapter", "other"), ("model_revision", "rev2"),
                             ("backend", "cpu")):
            with self.subTest(field=field):
                budget = replace(self.alternative, configuration=replace(self.smaller, **{field: value}))
                report = propose_configurations(self.request, (self.original, budget), self.inventory)
                self.assertEqual(report["alternatives"], [])

    def test_unknown_or_unsupported_precision_not_offered(self):
        for precisions in (None, frozenset({"fp32"})):
            report = propose_configurations(self.request, (self.original, self.alternative),
                                            replace(self.inventory, precisions=precisions))
            self.assertEqual(report["alternatives"], [])

    def test_ambiguous_budget_rejected(self):
        with self.assertRaises(ValueError):
            propose_configurations(self.request, (self.original, self.original), self.inventory)

    def test_rocm_zero_vram_budget_rejected(self):
        configuration = replace(self.request, backend="rocm")
        budget = replace(self.original, configuration=configuration, vram_bytes=0)
        inventory = replace(self.inventory, backend="rocm")
        self.assertEqual(inspect_resources(configuration, budget, inventory)["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
