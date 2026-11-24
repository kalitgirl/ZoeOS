import unittest
from contextlib import contextmanager
from unittest.mock import Mock
from skills.voicegen.runner import ZoeVoiceGenRunner


class VoiceGenActivityTests(unittest.TestCase):
    def test_synthesis_reports_activity(self):
        events = []
        @contextmanager
        def scope(source, *, owner_authorized):
            events.append((source, "start", owner_authorized))
            try:
                yield
            finally:
                events.append((source, "end", owner_authorized))
        bus = Mock(activity_scope=scope)
        runner = ZoeVoiceGenRunner("/tmp/zoe-test", activity_bus=bus)
        runner._synthesize = Mock(return_value={"ok": True})
        self.assertEqual(runner.synthesize("hello"), {"ok": True})
        self.assertEqual(events, [("speech_output","start",True),("speech_output","end",True)])

    def test_error_releases_activity(self):
        events = []
        @contextmanager
        def scope(source, *, owner_authorized):
            events.append("start")
            try:
                yield
            finally:
                events.append("end")
        runner = ZoeVoiceGenRunner("/tmp/zoe-test", activity_bus=Mock(activity_scope=scope))
        runner._synthesize = Mock(side_effect=RuntimeError("backend failed"))
        with self.assertRaises(RuntimeError):
            runner.synthesize("hello")
        self.assertEqual(events, ["start","end"])
