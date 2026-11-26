import unittest
from threading import RLock, Thread, Event
from types import SimpleNamespace
from unittest.mock import Mock
from zoeos_integration.zoespeech_turn_state import State, TurnState
from zoeos_integration.zoespeech_activity import ConversationActivity
from zoeos_integration.zoespeech_memory_bridge import ConversationMemoryBridge
from zoeos_integration.activity_bus import ActivityBus
from zoeos_integration.chat_lifecycle import ChatGate
from zoeos_integration.voice_turn_lifecycle import begin, advance, cancel, invalidate, complete


class VoiceLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.memory = Mock()
        self.memory.record.return_value = True
        turn = TurnState()
        bus = ActivityBus()
        self.r = SimpleNamespace(_lock=RLock(), conversation_turn=turn,
            conversation_activity=ConversationActivity(turn, bus), activity_bus=bus,
            conversation_memory_bridge=ConversationMemoryBridge(self.memory, turn),
            _attachment_context_used=False, _chat_gate=ChatGate())

    def speaking(self):
        g = begin(self.r, owner_authorized=True)
        for s in ('confirming','thinking','speaking'):
            self.assertTrue(advance(self.r, g, s, owner_authorized=True))
        return g

    def finish(self, g):
        return complete(self.r, g, 'question', 'reply', owner_authorized=True)

    def test_completion_once(self):
        g = self.speaking()
        self.assertTrue(self.finish(g))
        self.assertFalse(self.finish(g))
        self.memory.record.assert_called_once_with('question', 'reply')
        self.assertEqual(self.r.activity_bus.snapshot()['active_sources'], [])

    def test_invalidation_rejects_stale_completion(self):
        g = self.speaking()
        invalidate(self.r)
        self.assertFalse(self.finish(g))
        self.memory.record.assert_not_called()
        self.assertEqual(self.r.conversation_turn.state, State.IDLE)

    def test_stale_completion_does_not_close_new_turn(self):
        old = self.speaking()
        invalidate(self.r)
        new = self.speaking()
        self.assertFalse(self.finish(old))
        self.assertEqual(self.r.conversation_turn.state, State.SPEAKING)
        self.assertTrue(self.finish(new))

    def test_attachment_history_not_recorded(self):
        g = self.speaking()
        self.r._attachment_context_used = True
        self.assertFalse(self.finish(g))
        self.memory.record.assert_not_called()
        self.assertEqual(self.r.conversation_turn.state, State.IDLE)

    def test_no_memory_still_closes(self):
        self.r.conversation_memory_bridge = None
        self.assertFalse(self.finish(self.speaking()))
        self.assertEqual(self.r.conversation_turn.state, State.IDLE)

    def test_storage_error_closes(self):
        self.memory.record.side_effect = OSError('disk')
        self.assertFalse(self.finish(self.speaking()))
        self.assertEqual(self.r.conversation_turn.state, State.IDLE)
        self.assertEqual(self.r.activity_bus.snapshot()['active_sources'], [])

    def test_unauthorized_cannot_change_state(self):
        self.assertFalse(begin(self.r))
        g = self.speaking()
        self.assertFalse(cancel(self.r))
        self.assertFalse(advance(self.r, g, State.IDLE))
        self.assertFalse(complete(self.r, g, 'x', 'y'))
        self.assertEqual(self.r.conversation_turn.state, State.SPEAKING)
        self.memory.record.assert_not_called()

    def test_duplicate_begin_and_invalid_transition(self):
        g = begin(self.r, owner_authorized=True)
        self.assertFalse(begin(self.r, owner_authorized=True))
        self.assertFalse(advance(self.r, g, 'bad', owner_authorized=True))
        self.assertFalse(advance(self.r, g, 'speaking', owner_authorized=True))
        self.assertEqual(self.r.conversation_turn.generation, g)

    def test_busy_completion_is_nonblocking(self):
        g = self.speaking()
        ready, done = Event(), Event()
        def hold():
            with self.r._lock:
                ready.set()
                done.wait(3)
        t = Thread(target=hold); t.start()
        try:
            self.assertTrue(ready.wait(1))
            self.assertFalse(self.finish(g))
            self.memory.record.assert_not_called()
        finally:
            done.set(); t.join(2)
        self.assertTrue(self.finish(g))

    def test_invalid_generation_does_not_record(self):
        g = self.speaking()
        self.assertFalse(self.finish(True))
        self.assertFalse(self.finish(g + 1))
        self.memory.record.assert_not_called()
        self.assertTrue(self.finish(g))


if __name__ == '__main__':
    unittest.main()
