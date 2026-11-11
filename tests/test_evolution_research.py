import json
import unittest

from zoeos_integration.evolution_research import Finding, Gap, plan_experiments, export_plan


class ResearchPlannerTests(unittest.TestCase):
    def test_ranks_by_measured_gap(self):
        findings = [
            Finding("b", "Voice improvement", "https://example.org/b", "2026-11-09", "voice", "Paper"),
            Finding("a", "Coding improvement", "https://example.org/a", "2026-11-09", "coding", "Release"),
        ]
        gaps = [Gap("voice", 0.8, 0.9), Gap("coding", 0.2, 0.9)]
        plan = plan_experiments(findings, gaps)
        self.assertEqual([e.finding_id for e in plan], ["a", "b"])
        self.assertTrue(all(e.status == "proposed" for e in plan))
        self.assertEqual(json.loads(export_plan(plan))["schema_version"], 1)

    def test_no_unsupported_gap_or_duplicate(self):
        finding = Finding("x", "New model", "https://example.org/x", "2026-11-09", "vision", "Info")
        self.assertEqual(plan_experiments([finding, finding], [Gap("vision", 0.1, 0.8)]).__len__(), 1)
        self.assertEqual(plan_experiments([finding], []), [])

    def test_rejects_missing_provenance(self):
        with self.assertRaises(ValueError):
            plan_experiments([Finding("x", "Claim", "", "2026-11-09", "vision", "")], [Gap("vision", 0.1, 0.9)])


if __name__ == "__main__":
    unittest.main()
