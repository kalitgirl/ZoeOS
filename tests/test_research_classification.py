import unittest
from zoeos_integration.research_classification import classify_finding, classify_findings


class ClassificationTests(unittest.TestCase):
    def test_single_capability(self):
        item = {"title": "Improved speech synthesis", "summary": ""}
        self.assertEqual(classify_finding(item)["capability"], "voice")
        self.assertNotIn("capability", item)

    def test_ambiguous_not_guessed(self):
        item = {"title": "Speech synthesis and code generation", "summary": ""}
        self.assertEqual(classify_finding(item)["capability"], "unclassified")

    def test_no_match(self):
        self.assertEqual(classify_findings([{"title": "Unknown release"}])[0]["capability"], "unclassified")


if __name__ == "__main__":
    unittest.main()
