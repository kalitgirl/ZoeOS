import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from zoeos_integration import voice_turn_transcription as bound
from zoeos_integration.zoespeech_turn_state import State, TurnState


class BoundTranscriptionTests(unittest.TestCase):
    def setUp(self):
        self.turn = TurnState()
        self.runtime = SimpleNamespace(_lock=threading.RLock(), conversation_turn=self.turn)
        self.generation = self.turn.begin()
        self.result = {'ok': True, 'text': 'Hello Zoe', 'provider': 'zoespeech_local'}
        mock = patch.object(bound.transcription, 'transcribe_local_window', return_value=self.result)
        self.recognize = mock.start()
        self.addCleanup(mock.stop)

    def run_window(self, generation=None, **kwargs):
        return bound.listen_window(self.runtime, self.generation if generation is None else generation,
                                   b'audio', owner_authorized=True, **kwargs)

    def test_owner_required(self):
        with self.assertRaisesRegex(bound.transcription.TranscriptionError, 'owner_session_required'):
            bound.listen_window(self.runtime, self.generation, b'audio')
        self.recognize.assert_not_called()

    def test_current_result_is_provisional_and_no_state_change(self):
        result = self.run_window(vocabulary_context=True, learned_terms=('Zoe',))
        self.assertEqual(result, {**self.result, 'turn_generation': self.generation, 'provisional': True})
        self.assertNotIn('provisional', self.result)
        self.assertIs(self.turn.state, State.LISTENING)
        self.recognize.assert_called_once_with(b'audio', vocabulary_context=True, learned_terms=('Zoe',))

    def test_invalid_generation_or_state_rejected_before_decode(self):
        for generation in (True, 0, str(self.generation), self.generation + 1):
            with self.assertRaisesRegex(bound.transcription.TranscriptionError, 'stale_voice_generation'):
                self.run_window(generation)
        self.turn.advance(self.generation, State.CONFIRMING)
        with self.assertRaisesRegex(bound.transcription.TranscriptionError, 'stale_voice_generation'):
            self.run_window()
        self.recognize.assert_not_called()

    def test_cancel_and_restart_during_inference(self):
        entered, release = threading.Event(), threading.Event()
        outcomes = []
        def decode(*args, **kwargs):
            entered.set()
            if not release.wait(3):
                raise RuntimeError('fixture timeout')
            return self.result
        self.recognize.side_effect = decode
        def run():
            try:
                outcomes.append(self.run_window())
            except Exception as exc:
                outcomes.append(exc)
        thread = threading.Thread(target=run)
        thread.start()
        try:
            self.assertTrue(entered.wait(3))
            self.assertTrue(self.runtime._lock.acquire(timeout=1))
            try:
                self.turn.cancel()
                next_generation = self.turn.begin()
            finally:
                self.runtime._lock.release()
        finally:
            release.set()
            thread.join(4)
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(outcomes), 1)
        self.assertIsInstance(outcomes[0], bound.transcription.TranscriptionError)
        self.assertEqual(outcomes[0].code, 'stale_voice_generation')
        self.assertEqual(self.turn.generation, next_generation)
        self.assertIs(self.turn.state, State.LISTENING)

    def test_advance_during_inference(self):
        def decode(*args, **kwargs):
            with self.runtime._lock:
                self.turn.advance(self.generation, State.CONFIRMING)
            return self.result
        self.recognize.side_effect = decode
        with self.assertRaisesRegex(bound.transcription.TranscriptionError, 'stale_voice_generation'):
            self.run_window()

    def test_current_failure_preserved_and_stale_failure_replaced(self):
        error = bound.transcription.TranscriptionError('local_whisper_busy', 409)
        self.recognize.side_effect = error
        with self.assertRaises(bound.transcription.TranscriptionError) as caught:
            self.run_window()
        self.assertIs(caught.exception, error)
        def decode(*args, **kwargs):
            with self.runtime._lock:
                self.turn.cancel()
            raise error
        self.recognize.side_effect = decode
        with self.assertRaisesRegex(bound.transcription.TranscriptionError, 'stale_voice_generation'):
            self.run_window()
