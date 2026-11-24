"""Run focused free-runtime regression tests without hosted CI."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FILES = (
    "test_free_runtime_policy.py",
    "test_free_runtime_discovery.py",
    "test_local_llama_transport.py",
    "test_free_cognitive_routing.py",
    "test_local_model_selection.py",
    "test_local_memory_registry.py",
    "test_free_engine_gate.py",
)


def main():
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    with patch("socket.socket.connect", side_effect=AssertionError("network forbidden")), patch(
        "socket.socket.connect_ex", side_effect=AssertionError("network forbidden")
    ), patch("subprocess.Popen", side_effect=AssertionError("real subprocess forbidden")):
        for pattern in FILES:
            suite.addTests(loader.discover(str(ROOT / "tests"), pattern=pattern))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() and result.testsRun >= 23 else 1


if __name__ == "__main__":
    raise SystemExit(main())
