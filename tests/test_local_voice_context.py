import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from zoeos_integration import local_voice_context as c
from zoeos_integration import voice_cognitive_reply as v
from zoeos_integration import voice_turn_lifecycle as life
from zoeos_integration.cognitive_transport import LocalFallbackTransport
from zoeos_integration.local_gguf_transport import LocalGGUFTransport
import test_voice_confirmation as previous


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.local = object.__new__(LocalGGUFTransport)
        self.fallback = LocalFallbackTransport()
        self.session = SimpleNamespace(transport=self.local)
        self.runtime = SimpleNamespace(memory_model_context=True, _attachment_context_used=False)
        self.history = [{'role': 'assistant', 'content': 'Earlier reply'}]

    def test_exact_transport_and_attachment_gate(self):
        self.assertTrue(c.allows(self.local, self.history))
        self.assertTrue(c.allows(self.fallback))
        self.assertFalse(c.allows(self.fallback, self.history))
        self.assertFalse(c.allows(self.fallback, recalled_memory={'facts': []}))
        self.assertFalse(c.allows(Mock(name='local_gguf')))
        self.assertFalse(c.allows(self.local, attachments=[{}]))
        self.assertFalse(c.allows(self.local, [{'role': 'user', 'content': 'hi', 'attachments': []}]))
        self.assertFalse(c.allows(self.local, [{'role': 'system', 'content': 'hi'}]))
        self.assertFalse(c.allows(self.local, self.history * 13))

    def test_explicit_recall_and_privacy_gate(self):
        with patch('zoeos_integration.voice_memory_context.build_voice_context', return_value={'history': self.history}) as build:
            self.assertEqual(c.recall_kwargs(self.runtime, self.session, 'hello'), {})
            self.assertEqual(c.recall_kwargs(self.runtime, self.session, 'hello', recall=1), {})
            self.runtime.memory_model_context = False
            self.assertEqual(c.recall_kwargs(self.runtime, self.session, 'hello', recall=True), {})
            self.runtime.memory_model_context = True
            self.runtime._attachment_context_used = True
            self.assertEqual(c.recall_kwargs(self.runtime, self.session, 'hello', recall=True), {})
            self.runtime._attachment_context_used = False
            build.assert_not_called()
            self.assertEqual(c.recall_kwargs(self.runtime, self.session, 'hello', recall=True), {'history': self.history})
            build.assert_called_once_with(self.runtime, 'hello', owner_authorized=True)
            self.session.transport = self.fallback
            self.assertEqual(c.recall_kwargs(self.runtime, self.session, 'hello', recall=True), {})

    def test_malformed_history_fails_closed(self):
        with patch('zoeos_integration.voice_memory_context.build_voice_context', return_value={'history': [{'role': 'user', 'content': 'x', 'attachments': [{}]}], 'recalled_memory': {'facts': []}}):
            self.assertEqual(c.recall_kwargs(self.runtime, self.session, 'hello', recall=True), {})

    def test_bound_local_reply_and_recall(self):
        fixture = previous.ConfirmationTests()
        fixture.setUp(); self.addCleanup(fixture.doCleanups)
        r, g = fixture.r, fixture.g
        fixture.confirm(fixture.stage())
        r.memory_model_context = True
        r.cognitive_session = Mock(transport=self.local)
        r.cognitive_session.respond.return_value = SimpleNamespace(ok=True, skill_id=None, provider='local_gguf', message='Earlier reply')
        r.conversation_memory_bridge.record_completed.return_value = True
        with patch('zoeos_integration.voice_memory_context.build_voice_context', return_value={'history': self.history}):
            result = v.respond(r, g, owner_authorized=True, recall=True)
        r.cognitive_session.respond.assert_called_once_with('Hello Zoe', local_voice_only=True, history=self.history)
        self.assertEqual(result['assistant_text'], 'Earlier reply')
        self.assertTrue(result['memory_eligible'])
        r.conversation_memory_bridge.record_completed.assert_not_called()
        self.assertTrue(life.complete(r, g, 'Hello Zoe', 'Earlier reply', owner_authorized=True))
        r.conversation_memory_bridge.record_completed.assert_called_once_with(g, 'Hello Zoe', 'Earlier reply')

    def test_recall_revoked_before_reply_publication(self):
        fixture = previous.ConfirmationTests()
        fixture.setUp(); self.addCleanup(fixture.doCleanups)
        r, g = fixture.r, fixture.g
        fixture.confirm(fixture.stage())
        r.memory_model_context = True
        r.cognitive_session = Mock(transport=self.local)
        def revoke(*args, **kwargs):
            r.memory_model_context = False
            return SimpleNamespace(ok=True, skill_id=None, provider='local_gguf', message='Earlier reply')
        r.cognitive_session.respond.side_effect = revoke
        with patch('zoeos_integration.voice_memory_context.build_voice_context', return_value={'history': self.history}):
            self.assertIsNone(v.respond(r, g, owner_authorized=True, recall=True))
        r.conversation_memory_bridge.record_completed.assert_not_called()
        self.assertIsNone(r._voice_reply)
