import json
import tempfile
import unittest
from pathlib import Path

from zoeos_integration.research_evidence import EvidenceError, build_research_plan


class EvidenceIngestionTests(unittest.TestCase):
    def test_end_to_end_offline_plan(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            findings = root / "findings.json"
            benchmarks = root / "benchmarks.json"
            findings.write_text(json.dumps([{
                "identifier": "paper-1", "title": "Better voice",
                "source_url": "https://example.org/paper", "observed_at": "2026-11-09",
                "capability": "voice", "summary": "New research"
            }]), encoding="utf-8")
            benchmarks.write_text(json.dumps([{
                "capability": "voice", "baseline_score": 0.3,
                "target_score": 0.9, "importance": 2.0
            }]), encoding="utf-8")
            output = json.loads(build_research_plan(findings, benchmarks))
            self.assertEqual(output["experiments"][0]["finding_id"], "paper-1")
            self.assertEqual(output["experiments"][0]["priority"], 1.2)

    def test_invalid_schema_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            a, b = root / "a.json", root / "b.json"
            a.write_text('{"not": "an array"}', encoding="utf-8")
            b.write_text("[]", encoding="utf-8")
            with self.assertRaises(EvidenceError):
                build_research_plan(a, b)


if __name__ == "__main__":
    unittest.main()
