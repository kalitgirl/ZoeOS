import unittest
from zoeos_integration.activity_bus import ActivityBus


class ActivityBusTests(unittest.TestCase):
    def setUp(self):
        self.bus = ActivityBus()

    def test_unknown_sources_block_idle(self):
        self.assertFalse(self.bus.idle_confirmed())

    def test_all_sources_must_report_idle(self):
        for source in sorted(__import__("zoeos_integration.activity_bus", fromlist=["SOURCES"]).SOURCES):
            self.bus.report(source, False, owner_authorized=True)
        self.assertTrue(self.bus.idle_confirmed())

    def test_active_source_blocks_idle(self):
        for source in sorted(__import__("zoeos_integration.activity_bus", fromlist=["SOURCES"]).SOURCES):
            self.bus.report(source, False, owner_authorized=True)
        self.bus.report("video_generation", True, owner_authorized=True)
        self.assertFalse(self.bus.idle_confirmed())

    def test_authorization(self):
        self.assertFalse(self.bus.report("microphone", False))
        with self.assertRaises(ValueError):
            self.bus.report("unknown", True, owner_authorized=True)
