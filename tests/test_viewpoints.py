import unittest

from zoeos_integration.viewpoints import Evidence, Viewpoint


class ViewpointTests(unittest.TestCase):
    def test_opinion_revises_with_counterevidence(self):
        view = Viewpoint("open source AI")
        view.consider(Evidence("https://example.org/a", 1, 0.8, "Transparency"))
        initial = view.position
        view.consider(Evidence("https://example.org/b", -1, 1.0, "Better proprietary benchmark"))
        self.assertLess(view.position, initial)
        self.assertLess(view.confidence, 0.95)
        self.assertEqual(len(view.explain()["sources"]), 2)

    def test_rejects_invalid_evidence(self):
        view = Viewpoint("topic")
        with self.assertRaises(ValueError):
            view.consider(Evidence("source", 1, float("nan"), "claim"))
        self.assertEqual(view.evidence, [])


if __name__ == "__main__":
    unittest.main()
