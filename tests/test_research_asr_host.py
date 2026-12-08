import os
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from modules.ZoeVoiceGen.voxlock_asr_process import Supervisor
from zoeos_integration.research_asr_host import ResearchHost
from zoeos_integration.zoespeech_activity import ConversationActivity
from zoeos_integration.zoespeech_turn_state import State, TurnState
from zoeos_integration.voice_turn_lifecycle import begin, cancel, advance


class FakeSession:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def transcribe(self, path):
        if path != 'fast':
            Path(path).write_text('entered')
            time.sleep(30)
        return {'pid': os.getpid(), 'recognized_words': 1}


def factory():
    return FakeSession()


class HostTests(unittest.TestCase):
    def setUp(self):
        turn = TurnState()
        bus = Mock()
        bus.report.return_value = True
        self.r = SimpleNamespace(_lock=threading.RLock(), conversation_turn=turn,
            conversation_activity=ConversationActivity(turn, bus), _chat_gate=Mock())
        self.r._chat_gate.enter_voice.return_value = True
        self.s = Supervisor(factory)
        self.addCleanup(self.s.close)

    def attach(self):
        h = ResearchHost.attach(self.r, self.s, owner_authorized=True)
        self.assertIsNotNone(h)
        return h

    def start(self):
        return begin(self.r, owner_authorized=True)

    def measure(self, h, g):
        return h.measure(g, 'fast', owner_authorized=True)['response']['result']['pid']

    def test_explicit_attachment_and_reuse(self):
        self.assertIsNone(ResearchHost.attach(self.r, self.s))
        h = self.attach()
        self.assertIsNone(ResearchHost.attach(self.r, self.s, owner_authorized=True))
        g = self.start()
        with self.assertRaises(PermissionError):
            h.measure(g, 'fast')
        a = self.measure(h, g)
        self.assertEqual(a, self.measure(h, g))
        self.assertNotEqual(a, os.getpid())
        self.assertFalse(h.detach())
        self.assertTrue(h.detach(owner_authorized=True))
        self.assertIsNone(self.s._process)
        self.assertIs(self.r.conversation_turn.state, State.LISTENING)
        with self.assertRaises(RuntimeError):
            self.measure(h, g)

    def test_active_turn_blocks_attachment(self):
        self.start()
        self.assertIsNone(ResearchHost.attach(self.r, self.s, owner_authorized=True))
        self.assertIsNone(self.s._process)

    def slow_request(self, h, g, action):
        errors = []
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / 'entered'
            def run():
                try:
                    h.measure(g, marker, timeout=10, owner_authorized=True)
                except Exception as exc:
                    errors.append(exc)
            t = threading.Thread(target=run)
            t.start()
            try:
                deadline = time.monotonic() + 5
                while not marker.exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(marker.exists())
                action()
            finally:
                t.join(12)
            self.assertFalse(t.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], InterruptedError)
        self.assertIsNone(self.s._process)

    def test_cancel_recycles_actual_child(self):
        h = self.attach()
        g = self.start()
        old_pid = self.measure(h, g)
        self.slow_request(h, g, lambda: cancel(self.r, owner_authorized=True))
        g2 = self.start()
        self.assertNotEqual(old_pid, self.measure(h, g2))
        self.assertTrue(h.detach(owner_authorized=True))

    def test_detach_cancels_actual_child(self):
        h = self.attach()
        g = self.start()
        self.slow_request(h, g, lambda: h.detach(owner_authorized=True))
        self.assertIsNone(self.r._research_asr_handoff)
        self.assertIsNone(self.r._research_asr_host)
        self.assertIs(self.r.conversation_turn.state, State.LISTENING)

    def test_advance_revokes_actual_child(self):
        h = self.attach()
        g = self.start()
        self.slow_request(h, g, lambda: advance(self.r, g, State.CONFIRMING, owner_authorized=True))
        self.assertIs(self.r.conversation_turn.state, State.CONFIRMING)
        self.assertTrue(h.detach(owner_authorized=True))
