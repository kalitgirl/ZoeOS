import unittest
from unittest.mock import patch
from types import SimpleNamespace

from Zoeanimation.adapters.ltx2.guard import status, generate


class LTX2GuardTests(unittest.TestCase):
    def test_current_policy(self):
        result = status()
        self.assertFalse(result.licence_enabled)
        self.assertFalse(result.execution_ready)

    def test_generation_blocked(self):
        with self.assertRaises(RuntimeError):
            generate()

    def test_licence_flag_alone_does_not_enable_execution(self):
        spec = SimpleNamespace(repo_url="https://github.com/Lightricks/LTX-2.git",
                               recommended_version="1.6.1",
                               local_personal_enabled=True,
                               uk_personal_use_compatible=True)
        with patch.dict("Zoeanimation.adapters.ltx2.guard.UPSTREAMS", {"ltx2": spec}):
            self.assertTrue(status().licence_enabled)
            self.assertFalse(status().execution_ready)
            with self.assertRaises(RuntimeError):
                generate()


if __name__ == "__main__":
    unittest.main()
