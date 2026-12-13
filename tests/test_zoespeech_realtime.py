"""Offline checks for cloud opt-in and committed-item correlation."""
import os
import unittest
from unittest.mock import Mock, patch

from zoeos_integration import zoespeech_realtime as live


class LiveTests(unittest.TestCase):
    def setUp(self):
        self.session = live.Session(Mock())
        self.addCleanup(self.session.close)
        self.session.event({"type": "session.updated"})

    def event(self, kind, item, **fields):
        self.session.event({"type": kind, "item_id": item, **fields})

    def test_explicit_paid_cloud_opt_in(self):
        flags = {"ZOEOS_TRANSCRIPTION_PROVIDER": "cloud",
                 "ZOEOS_CLOUD_TRANSCRIPTION": "1", "ZOEOS_CLOUD_LIVE": "1",
                 "ZOEOS_ALLOW_PAID_SPEECH": "1"}
        with patch.dict(os.environ, flags, clear=True):
            self.assertTrue(live.requested())
            for key in flags:
                with patch.dict(os.environ, {key: ""}):
                    self.assertFalse(live.requested())
            with patch.dict(os.environ, {"ZOEOS_TRANSCRIPTION_PROVIDER": "local"}):
                self.assertFalse(live.requested())

    def test_precommit_final_is_ignored(self):
        self.event("conversation.item.input_audio_transcription.completed", "turn", transcript="early")
        self.session.committed = True
        self.event("input_audio_buffer.committed", "turn")
        self.assertIsNone(self.session.snapshot()["final"])

    def test_unrelated_final_is_ignored_and_early_matching_final_is_retained(self):
        self.session.committed = True
        self.event("conversation.item.input_audio_transcription.completed", "other", transcript="wrong")
        self.event("conversation.item.input_audio_transcription.completed", "turn", transcript="Hello Zoe")
        self.assertIsNone(self.session.snapshot()["final"])
        self.event("input_audio_buffer.committed", "turn")
        self.assertEqual(self.session.snapshot()["final"], "Hello Zoe")

    def test_ack_then_matching_final(self):
        self.session.committed = True
        self.event("input_audio_buffer.committed", "turn")
        self.event("conversation.item.input_audio_transcription.delta", "turn", delta="Hello")
        self.event("conversation.item.input_audio_transcription.completed", "other", transcript="wrong")
        self.assertIsNone(self.session.snapshot()["final"])
        self.assertEqual(self.session.snapshot()["partial"], "Hello")
        self.event("conversation.item.input_audio_transcription.completed", "turn", transcript="Hello Zoe")
        self.assertEqual(self.session.snapshot()["final"], "Hello Zoe")

    def test_error_is_sanitized(self):
        self.session.event({"type": "error", "error": {"message": "private provider details"}})
        self.assertEqual(self.session.snapshot()["error"], "live_provider_error")

    def test_buffers_are_bounded(self):
        for i in range(12):
            self.event("conversation.item.input_audio_transcription.delta", str(i), delta="x" * 60000)
        self.assertLessEqual(len(self.session.partials), 4)
        self.assertTrue(all(len(v) <= 50000 for v in self.session.partials.values()))


if __name__ == "__main__":
    unittest.main()
