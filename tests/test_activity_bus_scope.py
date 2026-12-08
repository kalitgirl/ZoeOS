import unittest
from zoeos_integration.activity_bus import ActivityBus


class ActivityScopeTests(unittest.TestCase):
    def setUp(self):
        self.bus = ActivityBus()
        for source in ("microphone","speech_output","conversation","research",
                       "coding","image_generation","video_generation",
                       "music_generation","rigging","animation","evolution"):
            self.bus.report(source, False, owner_authorized=True)

    def test_scope_reports_and_releases(self):
        with self.bus.activity_scope("video_generation", owner_authorized=True):
            self.assertIn("video_generation", self.bus.snapshot()["active_sources"])
        self.assertNotIn("video_generation", self.bus.snapshot()["active_sources"])

    def test_release_on_exception(self):
        with self.assertRaises(RuntimeError):
            with self.bus.activity_scope("coding", owner_authorized=True):
                raise RuntimeError("failed")
        self.assertNotIn("coding", self.bus.snapshot()["active_sources"])

    def test_unauthorised(self):
        with self.assertRaises(PermissionError):
            with self.bus.activity_scope("coding"):
                pass
