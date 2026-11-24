import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zoeos_integration.free_runtime_discovery import hardware_profile, inspect_local_model


class DiscoveryTests(unittest.TestCase):
    def test_hardware_never_claims_verified_gpu(self):
        self.assertFalse(hardware_profile()["gpu_verified"])

    def test_missing_model(self):
        with patch("shutil.which", return_value="/fake/runtime"):
            self.assertFalse(inspect_local_model(None, "runtime")["prerequisites_present"])

    def test_present_prerequisites_not_inference_proof(self):
        with tempfile.TemporaryDirectory() as folder:
            model = Path(folder) / "model.gguf"
            model.write_bytes(b"test")
            with patch("shutil.which", return_value="/fake/runtime"):
                result = inspect_local_model(model, "runtime")
            self.assertTrue(result["prerequisites_present"])
            self.assertFalse(result["inference_verified"])
            self.assertFalse(result["network_used"])

    def test_empty_model_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            model = Path(folder) / "empty.gguf"
            model.touch()
            with patch("shutil.which", return_value="/fake/runtime"):
                self.assertFalse(inspect_local_model(model, "runtime")["prerequisites_present"])
