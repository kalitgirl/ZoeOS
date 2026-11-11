import json
import tempfile
import unittest
from pathlib import Path

from zoeos_integration.research_history import record_plan, make_report


class ResearchHistoryTests(unittest.TestCase):
    def test_persists_and_deduplicates(self):
        plan = json.dumps({"experiments": [{
            "finding_id": "a", "title": "Improve voice", "capability": "voice",
            "status": "proposed", "source_url": "https://example.org/a", "priority": 0.5
        }]})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            self.assertEqual(record_plan(path, plan, recorded_at="2026-11-09")["new_experiments"], 1)
            self.assertEqual(record_plan(path, plan, recorded_at="2026-11-10")["new_experiments"], 0)
            self.assertEqual(len(json.loads(path.read_text())["experiments"]), 1)
            self.assertIn("Improve voice", make_report(path))


if __name__ == "__main__":
    unittest.main()
