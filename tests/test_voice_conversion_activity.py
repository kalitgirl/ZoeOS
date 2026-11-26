import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock
from modules.ZoeVoiceGen.studio.service import Studio


class VoiceConversionActivityTests(unittest.TestCase):
    def test_convert_activity_scope(self):
        events = []
        @contextmanager
        def scope(source, *, owner_authorized):
            events.append((source, "start"))
            try:
                yield
            finally:
                events.append((source, "end"))
        studio = Studio.__new__(Studio)
        studio.activity_bus = Mock(activity_scope=scope)
        studio._convert = Mock(return_value={"ok": True})
        self.assertEqual(studio.convert("profile", Path("input.wav")), {"ok": True})
        self.assertEqual(events, [("speech_output","start"),("speech_output","end")])

    def test_failed_conversion_releases_scope(self):
        events = []
        @contextmanager
        def scope(source, *, owner_authorized):
            events.append("start")
            try:
                yield
            finally:
                events.append("end")
        studio = Studio.__new__(Studio)
        studio.activity_bus = Mock(activity_scope=scope)
        studio._convert = Mock(side_effect=RuntimeError("conversion failed"))
        with self.assertRaises(RuntimeError):
            studio.convert("profile", Path("input.wav"))
        self.assertEqual(events, ["start","end"])
