import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from zoeos_integration import voice_confirmation as c, voice_turn_lifecycle as life
from zoeos_integration.zoespeech_activity import ConversationActivity
from zoeos_integration.zoespeech_turn_state import State, TurnState


class SequenceTests(unittest.TestCase):
    def setUp(self):
        turn = TurnState()
        bus = Mock(); bus.report.return_value = True
        self.r = SimpleNamespace(_lock=threading.RLock(), conversation_turn=turn,
            conversation_activity=ConversationActivity(turn, bus), _chat_gate=Mock(),
            conversation_memory_bridge=Mock(), _attachment_context_used=False)
        self.r._chat_gate.enter_voice.return_value = True
        self.g = life.begin(self.r, owner_authorized=True)
        p = patch.object(c.transcription, 'transcribe_local_window', return_value={
            'ok': True, 'text': 'hello hello', 'provider': 'zoespeech_local'})
        self.decode = p.start(); self.addCleanup(p.stop)

    def next(self, seq):
        return c.stage_next(self.r, self.g, seq, b'audio', owner_authorized=True)

    def confirm(self, receipt, text, count):
        return c.confirm(self.r, self.g, receipt, text, expected_windows=count,
                         owner_authorized=True, capture_complete=True)

    def test_order_repetition_exact_count_and_identity(self):
        first = self.next(0)
        self.decode.return_value['text'] = 'hello Zoe'
        latest = self.next(1)
        text = 'hello hello hello Zoe'
        self.assertEqual(latest['text'], text)
        self.assertIsNone(self.confirm(first, text, 2))
        self.assertIsNone(self.confirm(dict(latest), text, 2))
        self.assertIsNone(self.confirm(latest, text, 3))
        self.assertIsNone(self.confirm(latest, text, True))
        self.assertIsNone(self.confirm(latest, text, None))
        latest['text'] = 'altered'
        self.assertIsNone(self.confirm(latest, 'altered', 2))
        self.assertEqual(self.confirm(latest, text, 2), text)
        self.assertIs(self.r.conversation_turn.state, State.CONFIRMING)
        self.r.conversation_memory_bridge.record_completed.assert_not_called()

    def test_gap_poison_and_restart_only_new_turn(self):
        first = self.next(0)
        with self.assertRaisesRegex(c.transcription.TranscriptionError, 'invalid_voice_sequence'):
            self.next(2)
        self.assertIsNone(self.confirm(first, first['text'], 1))
        with self.assertRaisesRegex(c.transcription.TranscriptionError, 'invalid_voice_sequence'):
            self.next(0)
        life.cancel(self.r, owner_authorized=True)
        self.g = life.begin(self.r, owner_authorized=True)
        self.assertEqual(self.next(0)['next_sequence'], 1)

    def test_failed_window_poison(self):
        first = self.next(0)
        self.decode.return_value['text'] = ' '
        with self.assertRaisesRegex(c.transcription.TranscriptionError, 'invalid_voice_confirmation'):
            self.next(1)
        self.assertIsNone(self.confirm(first, first['text'], 1))
        with self.assertRaisesRegex(c.transcription.TranscriptionError, 'invalid_voice_sequence'):
            self.next(1)

    def test_modes_cannot_mix(self):
        self.next(0)
        with self.assertRaisesRegex(c.transcription.TranscriptionError, 'voice_sequence_active'):
            c.stage(self.r, self.g, b'audio', owner_authorized=True)
        life.cancel(self.r, owner_authorized=True)
        self.g = life.begin(self.r, owner_authorized=True)
        c.stage(self.r, self.g, b'audio', owner_authorized=True)
        with self.assertRaisesRegex(c.transcription.TranscriptionError, 'voice_single_window_active'):
            self.next(0)

    def test_window_and_text_caps(self):
        for i in range(c.MAX_WINDOWS):
            self.next(i)
        with self.assertRaisesRegex(c.transcription.TranscriptionError, 'invalid_voice_sequence'):
            self.next(c.MAX_WINDOWS)
        life.cancel(self.r, owner_authorized=True)
        self.g = life.begin(self.r, owner_authorized=True)
        self.decode.return_value['text'] = 'a' * 3000
        self.next(0)
        with self.assertRaisesRegex(c.transcription.TranscriptionError, 'invalid_voice_confirmation'):
            self.next(1)

    def test_concurrent_append_invalidates_sequence(self):
        entered, release = threading.Event(), threading.Event()
        errors = []
        def decode(*args, **kwargs):
            entered.set()
            if not release.wait(3):
                raise RuntimeError('barrier')
            return {'ok': True, 'text': 'hello', 'provider': 'zoespeech_local'}
        self.decode.side_effect = decode
        def worker():
            try:
                self.next(0)
            except Exception as exc:
                errors.append(exc)
        thread = threading.Thread(target=worker); thread.start()
        try:
            self.assertTrue(entered.wait(3))
            with self.assertRaisesRegex(c.transcription.TranscriptionError, 'invalid_voice_sequence'):
                self.next(1)
        finally:
            release.set(); thread.join(4)
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].code, 'stale_voice_confirmation')
        self.assertIsNone(self.r._voice_confirmation[4])
