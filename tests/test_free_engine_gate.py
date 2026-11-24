import unittest
from zoeos_integration.free_engine_gate import EngineProfile, SUBSYSTEMS, admit_engine
from zoeos_integration.free_runtime_policy import ProviderKind


class EngineGateTests(unittest.TestCase):
    def test_all_subsystems_deny_external(self):
        for subsystem in SUBSYSTEMS:
            for kind in (ProviderKind.PAID, ProviderKind.FREE_EXTERNAL, ProviderKind.UNKNOWN):
                with self.subTest(subsystem=subsystem, kind=kind):
                    self.assertFalse(admit_engine(EngineProfile(subsystem, kind, True)).allowed)

    def test_local_requires_availability(self):
        for subsystem in SUBSYSTEMS:
            self.assertTrue(admit_engine(EngineProfile(subsystem, ProviderKind.LOCAL, True)).allowed)
            self.assertFalse(admit_engine(EngineProfile(subsystem, ProviderKind.LOCAL, False)).allowed)

    def test_unknown_subsystem_denied(self):
        self.assertFalse(admit_engine(EngineProfile("unknown", ProviderKind.LOCAL, True)).allowed)
