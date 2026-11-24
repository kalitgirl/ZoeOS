import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from subprocess import CompletedProcess
from zoeos_integration.local_memory_probe import available_ram_mib
from zoeos_integration.local_model_registry import load_model_registry


class MemoryRegistryTests(unittest.TestCase):
    def test_macos_pages(self):
        output = "Mach Virtual Memory Statistics: (page size of 4096 bytes)\nPages free: 262144.\nPages speculative: 262144.\n"
        with patch("platform.system", return_value="Darwin"), patch("subprocess.run", return_value=CompletedProcess([], 0, output, "")):
            self.assertEqual(available_ram_mib(), 2048)

    def test_unknown_platform(self):
        with patch("platform.system", return_value="Unknown"):
            self.assertIsNone(available_ram_mib())

    def test_registry_valid_and_invalid(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "registry.json"
            profile = {"path": str(Path(folder)/"model.gguf"), "required_ram_mib": 1024, "quality_rank": 1, "tasks": ["coding"]}
            p.write_text(json.dumps([profile]))
            self.assertEqual(load_model_registry(p)[0].required_ram_mib, 1024)
            profile["required_ram_mib"] = True
            p.write_text(json.dumps([profile]))
            with self.assertRaises(ValueError):
                load_model_registry(p)
