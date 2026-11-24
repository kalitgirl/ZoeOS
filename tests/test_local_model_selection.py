import tempfile
import unittest
from pathlib import Path
from zoeos_integration.local_model_selection import LocalModel, select_model


class LocalModelSelectionTests(unittest.TestCase):
    def test_task_and_memory_budget(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "small.gguf"
            p.write_bytes(b"fixture")
            q = Path(folder) / "large.gguf"
            q.write_bytes(b"fixture")
            small = LocalModel(p, 1000, ("coding",), 1)
            large = LocalModel(q, 4000, ("coding",), 2)
            self.assertEqual(select_model([large, small], task="coding", available_ram_mib=4000), small)
            self.assertEqual(select_model([small, large], task="coding", available_ram_mib=8000), large)
            self.assertIsNone(select_model([small], task="reasoning", available_ram_mib=8000))

    def test_missing_model_and_invalid_budget(self):
        model = LocalModel(Path("/nonexistent/model.gguf"), 100, ("coding",), 1)
        self.assertIsNone(select_model([model], task="coding", available_ram_mib=8000))
        self.assertIsNone(select_model([model], task="coding", available_ram_mib=True))
