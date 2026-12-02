"""Exercise the actual cognitive session; only the native GGUF decoder is faked."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from zoeos_integration.cognitive_session import ZoeCognitiveSession
from zoeos_integration.cognitive_transport import LocalFallbackTransport, OpenAIResponsesTransport
from zoeos_integration.local_gguf_transport import LocalGGUFTransport


class LocalVoiceSessionTests(unittest.TestCase):
    def setUp(self):
        p = patch('urllib.request.urlopen', side_effect=AssertionError('network forbidden'))
        self.network = p.start()
        self.addCleanup(p.stop)
        self.registry = Mock()
        self.registry.get.return_value = None
        self.registry.to_manifest.return_value = {}
        self.orchestrator = Mock()

    def session(self, transport):
        session = ZoeCognitiveSession(self.registry, self.orchestrator, transport=transport,
            learning_signals_provider=Mock(side_effect=AssertionError('learning hook forbidden')),
            attachment_resolver=Mock(side_effect=AssertionError('attachment resolver forbidden')))
        return session

    def test_remote_provider_refused_before_generation(self):
        transport = OpenAIResponsesTransport(api_key='fixture-only', model='gpt-4o-mini')
        session = self.session(transport)
        with patch.object(transport, 'generate', side_effect=AssertionError('provider forbidden')) as generate:
            reply = session.respond('Help me organise a project.', local_voice_only=True)
            self.assertFalse(reply.ok)
            self.assertEqual(reply.provider_error, 'local_voice_cognition_unavailable')
            generate.assert_not_called()
        self.network.assert_not_called()

    def test_fallback_does_not_resolve_history_or_execute_skill(self):
        session = self.session(LocalFallbackTransport())
        with patch.object(session, '_resolve_history_attachments', side_effect=AssertionError('history resolver forbidden')), \
             patch.object(session, 'instructions', side_effect=AssertionError('capability hooks forbidden')):
            reply = session.respond('Help me organise a project.', local_voice_only=True)
            self.assertTrue(reply.ok)
            self.assertEqual(reply.provider, 'local_fallback')
            rejected = session.respond('/skill animation', local_voice_only=True)
            self.assertFalse(rejected.ok)
            self.assertEqual(rejected.provider_error, 'voice_skill_requires_chat')
            rejected = session.respond('Continue', history=[{'role': 'user', 'content': 'private'}], local_voice_only=True)
            self.assertFalse(rejected.ok)
        self.orchestrator.execute_skill.assert_not_called()
        self.network.assert_not_called()

    def test_gguf_text_context_reaches_actual_transport(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'fixture.gguf'
            path.write_bytes(b'GGUF synthetic fixture; not actual weights')
            transport = LocalGGUFTransport(path, hashlib.sha256(path.read_bytes()).hexdigest(), chat_format='chatml')
            session = self.session(transport)
            model = Mock()
            model.create_chat_completion.return_value = {'choices': [
                {'finish_reason': 'stop', 'message': {'content': 'Start by listing three priorities.'}}]}
            loader = Mock(return_value=model)
            history = [{'role': 'user', 'content': 'I have an afternoon free.'},
                       {'role': 'assistant', 'content': 'We can plan your afternoon.'}]
            query = 'Help me organise my afternoon.'
            with patch.dict(sys.modules, {'llama_cpp': Mock(Llama=loader)}), \
                 patch.object(session, '_resolve_history_attachments', side_effect=AssertionError('resolver forbidden')), \
                 patch.object(session, 'instructions', side_effect=AssertionError('capability hooks forbidden')):
                reply = session.respond(query, history=history, local_voice_only=True)
            self.assertTrue(reply.ok)
            self.assertEqual(reply.provider, 'local_gguf')
            loader.assert_called_once()
            rows = model.create_chat_completion.call_args.kwargs['messages']
            self.assertEqual(rows[0]['role'], 'system')
            self.assertEqual(rows[1:3], history)
            self.assertEqual(rows[-1], {'role': 'user', 'content': query})
            self.orchestrator.execute_skill.assert_not_called()
            self.network.assert_not_called()

    def test_gguf_attachment_history_rejected_before_loading(self):
        transport = object.__new__(LocalGGUFTransport)
        session = self.session(transport)
        with patch.object(transport, 'generate', side_effect=AssertionError('generation forbidden')) as generate:
            reply = session.respond('Continue', history=[{'role': 'user', 'content': 'private', 'attachments': []}], local_voice_only=True)
            self.assertFalse(reply.ok)
            self.assertEqual(reply.provider_error, 'local_voice_cognition_unavailable')
            generate.assert_not_called()
        self.network.assert_not_called()
