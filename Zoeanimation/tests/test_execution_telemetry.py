import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from Zoeanimation.execution_telemetry import completed_artifact_telemetry


class ExecutionTelemetryTests(unittest.TestCase):
    def test_completed_artifact(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.mp4"
            path.write_bytes(b"fixture only")
            with patch("Zoeanimation.execution_telemetry.perf_counter_ns", return_value=3_000_000_000), patch(
                "Zoeanimation.execution_telemetry._process_rss_high_water_bytes", return_value=4096
            ):
                report = completed_artifact_telemetry(path, 1_000_000_000, backend="cpu")
        self.assertEqual(report["elapsed_seconds"], 2)
        self.assertEqual(report["artifact_sha256"], hashlib.sha256(b"fixture only").hexdigest())
        self.assertEqual(report["artifact_bytes"], 12)
        self.assertEqual(report["process_lifetime_peak_rss_bytes"], 4096)
        self.assertIsNone(report["peak_ram_bytes"])
        self.assertIsNone(report["peak_vram_bytes"])
        self.assertFalse(report["generation_ready"])
        self.assertFalse(report["quality_verified"])
        self.assertFalse(report["provenance_verified"])

    def test_empty_and_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.mp4"
            with self.assertRaises(FileNotFoundError):
                completed_artifact_telemetry(path, 0, backend="cpu")
            path.touch()
            with self.assertRaises(ValueError):
                completed_artifact_telemetry(path, 0, backend="cpu")

    def test_invalid_clock(self):
        with patch("Zoeanimation.execution_telemetry.perf_counter_ns", return_value=100):
            for start in (True, -1, 100, 101):
                with self.subTest(start=start), self.assertRaises(ValueError):
                    completed_artifact_telemetry(Path("unused"), start, backend="cpu")
