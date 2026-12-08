import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from modules.ZoeVoiceGen.voxlock_asr_admission import Admission
from zoeos_integration.research_asr_handoff import ResearchHandoff
from zoeos_integration.zoespeech_activity import ConversationActivity
from zoeos_integration.zoespeech_turn_state import State, TurnState
from zoeos_integration.voice_turn_lifecycle import begin, advance, cancel, interrupt, invalidate


class Worker:
    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()
        self.cancel = None

    def transcribe(self, path, *, timeout, cancel):
        self.cancel = cancel
        self.started.set()
        if path == 'slow' and not self.release.wait(3):
            raise TimeoutError()
        return {'result': {'recognized_words': 1}}

    def close(self):
        self.release.set()


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        turn = TurnState()
        self.bus = Mock()
        self.bus.report.return_value = True
        self.r = SimpleNamespace(_lock=threading.RLock(), conversation_turn=turn,
            conversation_activity=ConversationActivity(turn, self.bus), _chat_gate=Mock())
        self.r._chat_gate.enter_voice.return_value = True
        self.worker = Worker()
        self.admission = Admission(self.worker)
        self.addCleanup(self.admission.close)
        self.h = ResearchHandoff(self.r, self.admission)

    def start(self):
        self.r._research_asr_handoff = self.h
        return begin(self.r, owner_authorized=True)

    def binding(self):
        return self.h.sync(owner_authorized=True)

    def test_default_unattached(self):
        g = begin(self.r, owner_authorized=True)
        self.assertEqual(g, 1)
        self.assertIsNone(self.h._binding)
        self.assertFalse(hasattr(self.r, '_research_asr_hook_failed'))

    def test_begin_binds_once(self):
        g = self.start()
        b = self.h._binding
        self.assertEqual(b.turn_generation, g)
        self.assertIs(self.binding(), b)
        self.assertFalse(advance(self.r, g + 1, State.CONFIRMING, owner_authorized=True))
        self.assertIs(self.h._binding, b)
        self.assertFalse(self.r._research_asr_hook_failed)

    def test_advance_revokes(self):
        g = self.start()
        b = self.binding()
        t = self.admission.transcribe(b.asr_generation, 'a')['ticket']
        self.assertTrue(advance(self.r, g, State.CONFIRMING, owner_authorized=True))
        self.assertFalse(self.admission.current(t))
        self.assertIsNone(self.h._binding)
        self.assertIs(self.r.conversation_turn.state, State.CONFIRMING)

    def test_interrupt_cancels_inflight(self):
        g = self.start()
        b = self.binding()
        errors = []
        def work():
            try:
                self.admission.transcribe(b.asr_generation, 'slow')
            except Exception as exc:
                errors.append(exc)
        t = threading.Thread(target=work)
        t.start()
        try:
            self.assertTrue(self.worker.started.wait(2))
            self.assertFalse(interrupt(self.r, g, owner_authorized=True))
            self.assertFalse(self.worker.cancel.is_set())
            self.assertTrue(interrupt(self.r, g, resources_stopped=True, owner_authorized=True))
            self.assertTrue(self.worker.cancel.is_set())
        finally:
            self.worker.release.set()
            t.join(4)
        self.assertFalse(t.is_alive())
        self.assertIsInstance(errors[0], InterruptedError)
        self.assertIs(self.r.conversation_turn.state, State.IDLE)
        self.r._chat_gate.leave_voice.assert_called_once()

    def test_invalidation_and_new_generation(self):
        old = self.start()
        b = self.binding()
        invalidate(self.r)
        self.assertIsNone(self.h._binding)
        new = begin(self.r, owner_authorized=True)
        self.assertGreater(new, old)
        self.assertNotEqual(self.binding().asr_generation, b.asr_generation)
        self.assertFalse(interrupt(self.r, old, resources_stopped=True, owner_authorized=True))
        self.assertEqual(self.binding().turn_generation, new)

    def test_hook_failure_does_not_block_live_turn(self):
        self.admission.close()
        g = self.start()
        self.assertEqual(g, 1)
        self.assertTrue(self.r._research_asr_hook_failed)
        self.assertTrue(cancel(self.r, owner_authorized=True))
        self.assertIs(self.r.conversation_turn.state, State.IDLE)
        self.r._chat_gate.leave_voice.assert_called_once()

    def test_activity_failure_revokes(self):
        g = self.start()
        b = self.binding()
        t = self.admission.transcribe(b.asr_generation, 'a')['ticket']
        self.bus.report.return_value = False
        self.assertFalse(advance(self.r, g, State.CONFIRMING, owner_authorized=True))
        self.assertFalse(self.admission.current(t))
        self.assertIs(self.r.conversation_turn.state, State.IDLE)

    def test_unauthorized_sync_or_begin(self):
        self.r._research_asr_handoff = self.h
        self.assertFalse(begin(self.r))
        self.assertIsNone(self.h.sync())
        self.assertIsNone(self.h._binding)
