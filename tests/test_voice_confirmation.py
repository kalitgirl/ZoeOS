import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from zoeos_integration import voice_confirmation as c, voice_turn_lifecycle as life
from zoeos_integration.zoespeech_activity import ConversationActivity
from zoeos_integration.zoespeech_turn_state import State, TurnState


class ConfirmationTests(unittest.TestCase):
    def setUp(self):
        turn = TurnState()
        bus = Mock()
        bus.report.return_value = True
        self.r = SimpleNamespace(_lock=threading.RLock(), conversation_turn=turn,
            conversation_activity=ConversationActivity(turn, bus), _chat_gate=Mock(),
            conversation_memory_bridge=Mock(), _attachment_context_used=False)
        self.r._chat_gate.enter_voice.return_value = True
        self.g = life.begin(self.r, owner_authorized=True)
        p = patch.object(c.transcription, 'transcribe_local_window', return_value={
            'ok': True, 'text': 'Hello Zoe', 'provider': 'zoespeech_local'})
        self.decode = p.start()
        self.addCleanup(p.stop)

    def stage(self):
        return c.stage(self.r, self.g, b'audio', owner_authorized=True)

    def confirm(self, receipt, text='Hello Zoe', **kwargs):
        return c.confirm(self.r, self.g, receipt, text, owner_authorized=True,
                         capture_complete=kwargs.get('capture_complete', True))

    def test_exact_once_and_no_memory(self):
        receipt = self.stage()
        self.assertIsNone(self.confirm(dict(receipt)))
        self.assertIsNone(self.confirm(receipt, 'changed'))
        self.assertIsNone(self.confirm(receipt, capture_complete=False))
        self.assertIsNone(c.confirm(self.r, self.g, receipt, 'Hello Zoe', capture_complete=True))
        receipt['text'] = 'changed'
        self.assertIsNone(self.confirm(receipt, 'changed'))
        self.assertEqual(self.confirm(receipt), 'Hello Zoe')
        self.assertIs(self.r.conversation_turn.state, State.CONFIRMING)
        self.assertIsNone(self.confirm(receipt))
        self.r.conversation_memory_bridge.record_completed.assert_not_called()

    def test_cancel_clears_and_old_receipt_rejected(self):
        receipt = self.stage()
        life.cancel(self.r, owner_authorized=True)
        self.assertIsNone(self.r._voice_confirmation)
        self.g = life.begin(self.r, owner_authorized=True)
        self.assertIsNone(self.confirm(receipt))
        self.r.conversation_memory_bridge.record_completed.assert_not_called()

    def test_advance_clears(self):
        receipt = self.stage()
        life.advance(self.r, self.g, State.CONFIRMING, owner_authorized=True)
        self.assertIsNone(self.r._voice_confirmation)
        self.assertIsNone(self.confirm(receipt))

    def test_new_stage_supersedes_old(self):
        old = self.stage()
        new = self.stage()
        self.assertIsNone(self.confirm(old))
        self.assertEqual(self.confirm(new), 'Hello Zoe')

    def test_invalid_or_failed_stage_clears(self):
        old = self.stage()
        self.decode.return_value = {'ok': True, 'provider': 'zoespeech_local', 'text': '/command'}
        with self.assertRaisesRegex(c.transcription.TranscriptionError, 'invalid_voice_confirmation'):
            self.stage()
        self.assertIsNone(self.r._voice_confirmation)
        self.assertIsNone(self.confirm(old))
        self.decode.side_effect = RuntimeError('failed')
        with self.assertRaisesRegex(RuntimeError, 'failed'):
            self.stage()
        self.assertIsNone(self.r._voice_confirmation)

    def test_cancel_during_stage(self):
        entered, release = threading.Event(), threading.Event()
        errors = []
        def decode(*args, **kwargs):
            entered.set()
            if not release.wait(3):
                raise RuntimeError('barrier')
            return {'ok': True, 'text': 'Hello Zoe', 'provider': 'zoespeech_local'}
        self.decode.side_effect = decode
        def run():
            try:
                self.stage()
            except Exception as exc:
                errors.append(exc)
        thread = threading.Thread(target=run)
        thread.start()
        try:
            self.assertTrue(entered.wait(3))
            life.cancel(self.r, owner_authorized=True)
            self.assertIsNone(self.r._voice_confirmation)
        finally:
            release.set()
            thread.join(4)
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].code, 'stale_voice_generation')
        self.assertIsNone(self.r._voice_confirmation)

    def test_failed_transition_consumes_receipt(self):
        receipt = self.stage()
        self.r.conversation_activity.bus.report.return_value = False
        self.assertIsNone(self.confirm(receipt))
        self.assertIsNone(self.r._voice_confirmation)
        self.assertIs(self.r.conversation_turn.state, State.IDLE)
        self.r.conversation_memory_bridge.record_completed.assert_not_called()
