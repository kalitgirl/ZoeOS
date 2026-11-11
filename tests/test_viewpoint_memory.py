import tempfile
import unittest
from pathlib import Path

from zoeos_integration.viewpoints import Evidence, Viewpoint
from zoeos_integration.viewpoint_memory import load_viewpoints, save_viewpoints


class ViewpointMemoryTests(unittest.TestCase):
    def test_roundtrip_and_revision(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "opinions.json"
            original = Viewpoint("open source")
            original.consider(Evidence("https://example.org/a", 1, 0.8, "Transparency"))
            save_viewpoints(path, {"open source": original})
            loaded = load_viewpoints(path)
            self.assertAlmostEqual(loaded["open source"].position, 1.0)
            loaded["open source"].consider(Evidence("https://example.org/b", -1, 1.0, "Counterexample"))
            save_viewpoints(path, loaded)
            self.assertLess(load_viewpoints(path)["open source"].position, 1.0)

    def test_missing_snapshot_is_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(load_viewpoints(Path(directory) / "missing.json"), {})


if __name__ == "__main__":
    unittest.main()
