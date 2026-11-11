import tempfile
import unittest
from pathlib import Path

from zoeos_integration.viewpoints import Evidence
from zoeos_integration.viewpoint_store import add_evidence, load_viewpoints


class ViewpointStoreTests(unittest.TestCase):
    def test_persists_revisable_view(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "views.json"
            first = add_evidence(path, "AI models", Evidence("https://example.org/a", 1, 0.8, "Evidence for"))
            second = add_evidence(path, "AI models", Evidence("https://example.org/b", -1, 1, "Evidence against"))
            self.assertGreater(first["position"], second["position"])
            self.assertEqual(len(load_viewpoints(path)["AI models"].evidence), 2)

    def test_invalid_topic_not_written(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "views.json"
            with self.assertRaises(ValueError):
                add_evidence(path, " ", Evidence("https://example.org/a", 1, 1, "Claim"))
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
