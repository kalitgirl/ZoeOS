import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
import test_voice_confirmation as previous
from zoeos_integration import voice_cognitive_reply as cognitive, voice_turn_lifecycle as life
from zoeos_integration.zoespeech_turn_state import State


class ReplyTests(unittest.TestCase):
    def setUp(self):
        fixture = previous.ConfirmationTests()
        fixture.setUp(); self.addCleanup(fixture.doCleanups)
        self.r, self.g = fixture.r, fixture.g
        self.r.conversation_memory_bridge.record_completed.return_value = True
        self.r.cognitive_session = Mock()
        self.reply = SimpleNamespace(ok=True, skill_id=None, provider='local_identity', message='I am Zoe.')
        self.r.cognitive_session.respond.return_value = self.reply
        fixture.confirm(fixture.stage())

    def respond(self):
        return cognitive.respond(self.r, self.g, owner_authorized=True)

    def test_exact_response_and_completed_memory(self):
        self.assertIsNone(cognitive.respond(self.r, self.g))
        self.r.cognitive_session.respond.assert_not_called()
        result = self.respond()
        self.r.cognitive_session.respond.assert_called_once_with('Hello Zoe', local_voice_only=True)
        self.assertEqual(result['assistant_text'], 'I am Zoe.')
        self.assertIsNone(self.respond())
        self.assertFalse(life.complete(self.r, self.g, 'Hello Zoe', 'altered', owner_authorized=True))
        self.r.conversation_memory_bridge.record_completed.assert_not_called()
        self.assertTrue(life.complete(self.r, self.g, 'Hello Zoe', 'I am Zoe.', owner_authorized=True))
        self.r.conversation_memory_bridge.record_completed.assert_called_once_with(self.g, 'Hello Zoe', 'I am Zoe.')
        self.assertIsNone(self.r._voice_reply)

    def test_fallback_reply_never_retained(self):
        self.reply.provider = 'local_fallback'
        self.assertFalse(self.respond()['memory_eligible'])
        self.assertFalse(life.complete(self.r, self.g, 'Hello Zoe', 'I am Zoe.', owner_authorized=True))
        self.r.conversation_memory_bridge.record_completed.assert_not_called()
        self.assertIs(self.r.conversation_turn.state, State.IDLE)

    def test_unapproved_provider_rejected(self):
        self.reply.provider = 'openai_responses'
        self.assertIsNone(self.respond())
        self.assertIs(self.r.conversation_turn.state, State.IDLE)
        self.r.conversation_memory_bridge.record_completed.assert_not_called()

    def test_failed_reply_and_missing_session(self):
        session = self.r.cognitive_session
        self.r.cognitive_session = None
        self.assertIsNone(self.respond())
        self.assertIs(self.r.conversation_turn.state, State.CONFIRMING)
        self.r.cognitive_session = session
        self.reply.ok = False
        self.assertIsNone(self.respond())
        self.assertIs(self.r.conversation_turn.state, State.IDLE)

    def test_cancel_restart_during_response(self):
        entered, release = threading.Event(), threading.Event()
        results = []
        def slow(*args, **kwargs):
            entered.set()
            if not release.wait(3):
                raise RuntimeError('test barrier')
            return self.reply
        self.r.cognitive_session.respond.side_effect = slow
        thread = threading.Thread(target=lambda: results.append(self.respond()))
        thread.start()
        try:
            self.assertTrue(entered.wait(3))
            self.assertFalse(life.advance(self.r, self.g, State.SPEAKING, owner_authorized=True))
            life.cancel(self.r, owner_authorized=True)
            new = life.begin(self.r, owner_authorized=True)
        finally:
            release.set(); thread.join(4)
        self.assertFalse(thread.is_alive())
        self.assertEqual(results, [None])
        self.assertEqual(self.r.conversation_turn.generation, new)
        self.assertIs(self.r.conversation_turn.state, State.LISTENING)
        self.r.conversation_memory_bridge.record_completed.assert_not_called()

    def test_exception_releases_turn(self):
        self.r.cognitive_session.respond.side_effect = RuntimeError('failure')
        with self.assertRaisesRegex(RuntimeError, 'failure'):
            self.respond()
        self.assertIsNone(self.r._voice_reply)
        self.assertIs(self.r.conversation_turn.state, State.IDLE)
