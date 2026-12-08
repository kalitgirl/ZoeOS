import threading
import unittest
from types import SimpleNamespace
from modules.ZoeVoiceGen.voxlock_asr_admission import Admission
from zoeos_integration.research_asr_handoff import ResearchHandoff, Binding
from zoeos_integration.zoespeech_turn_state import State, TurnState


class Worker:
    def transcribe(self, path, *, timeout, cancel):
        return {'result': {'recognized_words': 1}}

    def close(self):
        pass


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.turn = TurnState()
        self.runtime = SimpleNamespace(_lock=threading.RLock(), conversation_turn=self.turn)
        self.admission = Admission(Worker())
        self.addCleanup(self.admission.close)
        self.h = ResearchHandoff(self.runtime, self.admission)
        self.g = self.turn.begin()

    def bind(self):
        return self.h.bind(self.g, owner_authorized=True)

    def ticket(self, b):
        return self.admission.transcribe(b.asr_generation, 'fixture')['ticket']

    def test_claim_once_without_turn_mutation(self):
        b = self.bind()
        t = self.ticket(b)
        self.assertTrue(self.h.claim(b, t, owner_authorized=True))
        self.assertFalse(self.h.claim(b, t, owner_authorized=True))
        self.assertIs(self.turn.state, State.LISTENING)

    def test_owner_required(self):
        self.assertIsNone(self.h.bind(self.g))
        b = self.bind()
        t = self.ticket(b)
        self.assertFalse(self.h.claim(b, t))
        self.assertFalse(self.h.revoke(b))
        self.assertTrue(self.h.claim(b, t, owner_authorized=True))

    def test_new_turn_rejects_old_result(self):
        b = self.bind()
        t = self.ticket(b)
        with self.runtime._lock:
            self.turn.cancel()
            self.g = self.turn.begin()
        self.assertFalse(self.h.claim(b, t, owner_authorized=True))
        self.assertFalse(self.admission.current(t))
        self.assertIs(self.turn.state, State.LISTENING)
        self.assertEqual(self.turn.generation, self.g)

    def test_advance_rejects(self):
        b = self.bind()
        t = self.ticket(b)
        with self.runtime._lock:
            self.turn.advance(self.g, State.CONFIRMING)
        self.assertFalse(self.h.claim(b, t, owner_authorized=True))
        self.assertIsNone(self.bind())
        self.assertIs(self.turn.state, State.CONFIRMING)

    def test_rebind_and_exact_identity(self):
        old = self.bind()
        old_t = self.ticket(old)
        b = self.bind()
        t = self.ticket(b)
        fake = Binding(b.turn_generation, b.asr_generation)
        self.assertFalse(self.h.claim(fake, t, owner_authorized=True))
        self.assertFalse(self.h.claim(old, old_t, owner_authorized=True))
        self.assertFalse(self.h.claim(b, old_t, owner_authorized=True))
        self.assertTrue(self.h.claim(b, t, owner_authorized=True))

    def test_revoke_does_not_change_turn(self):
        b = self.bind()
        t = self.ticket(b)
        self.assertTrue(self.h.revoke(b, owner_authorized=True))
        self.assertFalse(self.h.revoke(b, owner_authorized=True))
        self.assertFalse(self.h.claim(b, t, owner_authorized=True))
        self.assertIs(self.turn.state, State.LISTENING)

    def test_stale_generation_and_bool(self):
        for g in (self.g + 1, True, 0):
            self.assertIsNone(self.h.bind(g, owner_authorized=True))

    def test_claim_after_locked_cancellation(self):
        b = self.bind()
        t = self.ticket(b)
        ready = threading.Event()
        results = []
        def claim():
            ready.set()
            results.append(self.h.claim(b, t, owner_authorized=True))
        with self.runtime._lock:
            thread = threading.Thread(target=claim)
            thread.start()
            self.assertTrue(ready.wait(2))
            self.turn.cancel()
        thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(results, [False])
