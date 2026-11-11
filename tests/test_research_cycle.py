import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from zoeos_integration.research_cycle import run_cycle


class ResearchCycleTests(unittest.TestCase):
    @patch("zoeos_integration.research_cycle.collect_feed")
    def test_cycle_creates_artifacts(self, collect):
        collect.return_value = [{
            "identifier": "p1", "title": "Speech synthesis research",
            "source_url": "https://example.org/p1", "observed_at": "2026-11-09",
            "capability": "unclassified", "summary": "voice"
        }]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            benchmarks = root / "benchmarks.json"
            benchmarks.write_text(json.dumps([{
                "capability": "voice", "baseline_score": 0.4,
                "target_score": 0.9
            }]), encoding="utf-8")
            result = run_cycle(feeds=["https://example.org/feed"], benchmarks=benchmarks, workspace=root / "output")
            self.assertEqual(result["new_experiments"], 1)
            self.assertTrue((root / "output" / "report.md").exists())
            second = run_cycle(feeds=["https://example.org/feed"], benchmarks=benchmarks, workspace=root / "output")
            self.assertEqual(second["new_experiments"], 0)

    @patch("zoeos_integration.research_cycle.collect_feed", side_effect=OSError("offline"))
    def test_failed_feed_not_reported_as_success(self, collect):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(RuntimeError):
                run_cycle(feeds=["https://example.org/feed"], benchmarks="missing.json", workspace=directory)


if __name__ == "__main__":
    unittest.main()
