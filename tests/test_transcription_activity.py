import unittest
from contextlib import contextmanager
from unittest.mock import Mock, patch
from zoeos_integration import transcription


class TranscriptionActivityTests(unittest.TestCase):
    def test_local_window_activity_released(self):
        events = []
        @contextmanager
        def scope(source, *, owner_authorized):
            events.append((source, "start"))
            try:
                yield
            finally:
                events.append((source, "end"))
        bus = Mock(activity_scope=scope)
        with patch.object(transcription, "_transcribe_local_window", return_value={"text":"hello"}):
            result = transcription.transcribe_local_window(b"audio", activity_bus=bus)
        self.assertEqual(result, {"text":"hello"})
        self.assertEqual(events, [("microphone","start"),("microphone","end")])

    def test_failure_releases_activity(self):
        events = []
        @contextmanager
        def scope(source, *, owner_authorized):
            events.append("start")
            try:
                yield
            finally:
                events.append("end")
        bus = Mock(activity_scope=scope)
        with patch.object(transcription, "_transcribe", side_effect=RuntimeError("decode failed")):
            with self.assertRaises(RuntimeError):
                transcription.transcribe(b"audio","audio/wav",activity_bus=bus)
        self.assertEqual(events, ["start","end"])
