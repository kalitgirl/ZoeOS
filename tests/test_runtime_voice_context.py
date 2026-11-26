import unittest
import tempfile
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import Mock
from zoeos_integration.conversation_memory import Memory
from zoeos_ui.runtime import ZoeVisualRuntime, RuntimeMessage


class VoiceContextTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.memory = Memory(Path(tmp.name)/'memory')
        self.runtime = ZoeVisualRuntime(memory=self.memory, memory_model_context=True)

    def test_owner_voice_context_includes_recall_and_history(self):
        self.runtime.memory_controller = Mock()
        self.runtime.memory_controller.recall.return_value = {"results":[]}
        self.runtime._messages.append(RuntimeMessage("user","Earlier topic",datetime.now(timezone.utc).isoformat()))
        result = self.runtime.voice_turn_context("related question", owner_authorized=True)
        self.assertEqual(result["history"][0]["content"],"Earlier topic")
        self.assertEqual(result["recalled_memory"],{"facts":[],"turns":[]})

    def test_unauthorized_or_invalid_query(self):
        self.assertIsNone(self.runtime.voice_turn_context("hello"))
        self.assertIsNone(self.runtime.voice_turn_context(" ",owner_authorized=True))

    def test_attachment_context_disables_voice_recall(self):
        self.runtime._attachment_context_used = True
        self.assertIsNone(self.runtime.voice_turn_context("hello",owner_authorized=True))

    def test_memory_model_context_opt_in(self):
        self.runtime.memory_model_context = False
        self.assertIsNone(self.runtime.voice_turn_context("hello",owner_authorized=True))

    def test_voice_context_recovers_recent_saved_dialogue_even_without_query_match(self):
        self.memory.record("Earlier conversation","A previous answer")
        result = self.runtime.voice_turn_context("unrelated topic",owner_authorized=True)
        self.assertEqual(result["history"],[
            {"role":"user","content":"Earlier conversation"},
            {"role":"assistant","content":"A previous answer"}])

    def test_text_context_preserves_current_request_and_prior_voice_turn(self):
        from zoeos_integration.cognitive_session import CognitiveTurn
        self.memory.record("A question","A prior spoken reply")
        session = Mock()
        session.respond.return_value = CognitiveTurn(True,"A new response","nod","calm")
        self.runtime.attach_cognitive_session(session)
        result = self.runtime.chat("A question",owner_authorized=True)
        self.assertTrue(result["ok"])
        history = session.respond.call_args.kwargs["history"]
        self.assertEqual([r["content"] for r in history],
                         ["A question","A prior spoken reply","A question"])
