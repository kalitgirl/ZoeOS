import unittest
from types import SimpleNamespace
from threading import RLock
from unittest.mock import Mock
from zoeos_integration.zoespeech_turn_state import State, TurnState, MAX_TURN_SECONDS
from zoeos_integration.zoespeech_activity import ConversationActivity
from zoeos_integration.zoespeech_memory_bridge import ConversationMemoryBridge
from zoeos_integration.activity_bus import ActivityBus
from zoeos_integration.chat_lifecycle import ChatGate
from zoeos_integration.voice_turn_lifecycle import begin, advance, complete, recovery_due, interrupt


class VoiceRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.now = 100
        turn = TurnState(clock=lambda: self.now)
        bus = ActivityBus()
        self.memory = Mock()
        self.memory.record.return_value = True
        self.r = SimpleNamespace(_lock=RLock(), conversation_turn=turn,
            conversation_activity=ConversationActivity(turn, bus), activity_bus=bus,
            conversation_memory_bridge=ConversationMemoryBridge(self.memory, turn),
            _attachment_context_used=False, _chat_gate=ChatGate())

    def start(self):
        return begin(self.r, owner_authorized=True)

    def due(self, g):
        return recovery_due(self.r, g, owner_authorized=True)

    def recover(self, g, **kw):
        opts = dict(owner_authorized=True, resources_stopped=True, expired_only=True)
        opts.update(kw)
        return interrupt(self.r, g, **opts)

    def test_deadline_is_advisory_and_exact(self):
        g = self.start(); self.now += MAX_TURN_SECONDS-1
        self.assertFalse(self.due(g)); self.assertFalse(self.recover(g))
        self.now += 1
        self.assertTrue(self.due(g))
        self.assertFalse(self.r._chat_gate.enter())
        self.assertEqual(self.r.conversation_turn.state, State.LISTENING)

    def test_expired_recovery_requires_host_confirmation(self):
        g = self.start(); self.now += MAX_TURN_SECONDS
        for value in (False, None, 1):
            self.assertFalse(self.recover(g, resources_stopped=value))
        self.assertTrue(self.recover(g))
        self.assertEqual(self.r.conversation_turn.state, State.IDLE)
        self.assertEqual(self.r.activity_bus.snapshot()['active_sources'], [])
        self.assertTrue(self.r._chat_gate.enter()); self.r._chat_gate.leave()

    def test_early_interrupt_only_when_explicit(self):
        g = self.start()
        self.assertFalse(self.recover(g))
        self.assertTrue(self.recover(g, expired_only=False))
        self.assertFalse(self.due(g))
        self.assertEqual(self.r.conversation_turn.state, State.IDLE)

    def test_old_generation_cannot_interrupt_new_turn(self):
        g = self.start(); self.assertTrue(self.recover(g, expired_only=False))
        new = self.start(); self.now += MAX_TURN_SECONDS
        self.assertFalse(self.recover(g)); self.assertTrue(self.due(new))
        self.assertFalse(self.r._chat_gate.enter())
        self.assertTrue(self.recover(new))

    def test_wrong_generation_does_not_report_expiry(self):
        g = self.start(); self.now += MAX_TURN_SECONDS
        for wrong in (True, None, str(g), g+1):
            self.assertFalse(self.due(wrong)); self.assertFalse(self.recover(wrong))

    def test_owner_required(self):
        g = self.start(); self.now += MAX_TURN_SECONDS
        self.assertFalse(recovery_due(self.r, g))
        self.assertFalse(self.recover(g, owner_authorized=False))
        self.assertFalse(self.recover(g, owner_authorized=1))
        self.assertTrue(self.due(g))

    def test_transition_does_not_extend_deadline(self):
        g = self.start(); self.now += MAX_TURN_SECONDS-1
        self.assertTrue(advance(self.r,g,State.CONFIRMING,owner_authorized=True))
        self.now += 1; self.assertTrue(self.due(g))

    def test_interrupted_speech_cannot_write_memory(self):
        g = self.start()
        for state in (State.CONFIRMING,State.THINKING,State.SPEAKING):
            self.assertTrue(advance(self.r,g,state,owner_authorized=True))
        self.assertTrue(self.recover(g,expired_only=False))
        self.assertFalse(complete(self.r,g,'question','reply',owner_authorized=True))
        self.memory.record.assert_not_called()

    def test_normal_completion_resets_deadline(self):
        g = self.start()
        for state in (State.CONFIRMING,State.THINKING,State.SPEAKING):
            self.assertTrue(advance(self.r,g,state,owner_authorized=True))
        self.assertTrue(complete(self.r,g,'question','reply',owner_authorized=True))
        self.now += MAX_TURN_SECONDS
        self.assertFalse(self.due(g)); new=self.start(); self.assertFalse(self.due(new))

    def test_idle_recovery_cannot_release_text(self):
        self.assertTrue(self.r._chat_gate.enter('a'*32))
        self.assertFalse(self.recover(0,expired_only=False))
        self.assertFalse(self.r._chat_gate.enter())
        self.assertTrue(self.r._chat_gate.cancel('a'*32)); self.r._chat_gate.leave()


if __name__ == '__main__': unittest.main()
