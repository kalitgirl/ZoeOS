import unittest

from zoeos_integration.free_runtime_policy import ProviderKind, admit_provider


class FreeRuntimePolicyTests(unittest.TestCase):
    def test_available_local_allowed(self):
        self.assertTrue(admit_provider(ProviderKind.LOCAL, available=True).allowed)

    def test_unavailable_local_denied(self):
        self.assertFalse(admit_provider(ProviderKind.LOCAL, available=False).allowed)

    def test_external_denied(self):
        for kind in (ProviderKind.FREE_EXTERNAL, ProviderKind.PAID, ProviderKind.UNKNOWN):
            for available in (True, False):
                with self.subTest(kind=kind, available=available):
                    self.assertFalse(admit_provider(kind, available=available).allowed)

    def test_untrusted_classification_denied(self):
        self.assertFalse(admit_provider("local", available=True).allowed)

    def test_invalid_availability_denied(self):
        for value in (1, "true", None):
            self.assertFalse(admit_provider(ProviderKind.LOCAL, available=value).allowed)


if __name__ == "__main__":
    unittest.main()
