import json
import tempfile
import unittest
from pathlib import Path

from zoeos_integration.research_pipeline import run_pipeline


class PipelineTests(unittest.TestCase):
    def test_classification_to_prioritised_experiment(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            findings = root / "findings.json"
            benchmarks = root / "benchmarks.json"
            findings.write_text(json.dumps([{
                "identifier": "speech-1",
                "title": "New speech synthesis model",
                "source_url": "https://example.org/paper",
                "observed_at": "2026-11-09",
                "capability": "unclassified",
                "summary": "Better voice quality"
            }]), encoding="utf-8")
            benchmarks.write_text(json.dumps([{
                "capability": "voice",
                "baseline_score": 0.4,
                "target_score": 0.9,
                "importance": 1.0
            }]), encoding="utf-8")
            plan = json.loads(run_pipeline(findings, benchmarks))
            self.assertEqual(len(plan["experiments"]), 1)
            self.assertEqual(plan["experiments"][0]["capability"], "voice")
            self.assertEqual(plan["experiments"][0]["status"], "proposed")

    def test_unclassified_not_scheduled(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            a, b = root / "a.json", root / "b.json"
            a.write_text(json.dumps([{
                "identifier": "unknown", "title": "Generic release",
                "source_url": "https://example.org/release",
                "observed_at": "2026-11-09", "capability": "voice", "summary": ""
            }]), encoding="utf-8")
            b.write_text(json.dumps([{"capability": "voice", "baseline_score": 0.1, "target_score": 0.9}]), encoding="utf-8")
            self.assertEqual(json.loads(run_pipeline(a, b))["experiments"], [])


if __name__ == "__main__":
    unittest.main()
