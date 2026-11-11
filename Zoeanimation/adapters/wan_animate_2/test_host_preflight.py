"""Offline tests for the Wan-Animate-2 host inventory report."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from .host_preflight import inspect_host
from .request import MODEL_IDS


class HostPreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.cache = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def cache_model(self, model_id: str) -> None:
        snapshot = self.cache / ("models--" + model_id.replace("/", "--")) / "snapshots" / "fixture"
        snapshot.mkdir(parents=True)

    def test_missing_packages_and_cache_are_reported_without_readiness(self) -> None:
        report = inspect_host(
            cache_root=self.cache,
            python_version="3.11.8",
            diffusers_version=None,
            torch_version=None,
            devices=("cpu",),
        )
        payload = report.to_dict()
        self.assertEqual(report.status, "needs_setup")
        self.assertFalse(payload["generation_ready"])
        self.assertFalse(payload["network_access"])
        self.assertIn("needs_setup", {check.status for check in report.checks})

    def test_old_python_and_diffusers_are_blockers(self) -> None:
        report = inspect_host(
            cache_root=self.cache,
            python_version="3.10.14",
            diffusers_version="0.40.0",
            torch_version="2.7.0",
            devices=("cpu",),
        )
        self.assertEqual(report.status, "blocked")
        self.assertEqual(
            {check.name for check in report.checks if check.status == "blocked"},
            {"python", "diffusers"},
        )

    def test_cached_model_is_detected_but_never_claimed_ready(self) -> None:
        model_id = next(iter(MODEL_IDS.values()))
        self.cache_model(model_id)
        report = inspect_host(
            cache_root=self.cache,
            python_version="3.11.8",
            diffusers_version="0.42.1",
            torch_version="2.7.0",
            devices=("cpu", "cuda"),
        )
        self.assertIn(model_id, report.cached_models)
        self.assertEqual(report.devices, ("cpu", "cuda"))
        self.assertEqual(report.status, "needs_validation")
        self.assertFalse(report.to_dict()["generation_ready"])

    def test_empty_or_unreadable_cache_is_safe(self) -> None:
        report = inspect_host(
            cache_root=self.cache / "missing",
            python_version="3.11.8",
            diffusers_version="0.42.1",
            torch_version="2.7.0",
            devices=("cpu",),
        )
        self.assertEqual(report.cached_models, ())
        self.assertEqual(report.status, "needs_setup")


if __name__ == "__main__":
    unittest.main()
