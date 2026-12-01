"""Local pipeline admission/cache contracts; no model weights or provider calls."""
import io
from pathlib import Path
import threading
import unittest
from unittest.mock import Mock, patch
import wave

from zoeos_integration import zoespeech_local as local


class LocalAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.config = {'configured': True, 'backend': 'onnx',
                       'checkpoint': Path('/fixture/model'), 'model': 'tiny.en'}
        self.decoder = Mock()
        self.decoder.transcribe.return_value = {'text': 'Hello Zoe'}
        patches = [
            patch.object(local, '_MODEL', None),
            patch.object(local, '_MODEL_KEY', None),
            patch.object(local, 'configuration', return_value=self.config),
            patch.object(local.zoespeech_onnx, 'OnnxWhisper', return_value=self.decoder),
            patch.object(local.zoespeech_isolation, 'isolate', side_effect=lambda pcm: pcm),
            patch.object(local.zoespeech_speaker, 'match'),
            patch.object(local.zoespeech_vocabulary, 'decoder_options', return_value={}),
        ]
        self.mocks = []
        for item in patches:
            self.mocks.append(item.start())
            self.addCleanup(item.stop)
        self.loader = self.mocks[3]
        self.isolate = self.mocks[4]
        self.speaker = self.mocks[5]
        buf = io.BytesIO()
        with wave.open(buf, 'wb') as wav:
            wav.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
            wav.writeframes(b'\x01\x00' * 16000)
        self.audio = buf.getvalue()

    def test_success_reuses_model(self):
        for _ in range(2):
            self.assertEqual(local.transcribe(self.audio)['text'], 'Hello Zoe')
        self.loader.assert_called_once()
        self.assertEqual(self.decoder.transcribe.call_count, 2)

    def test_failed_inference_evicts_model(self):
        local.transcribe(self.audio)
        self.decoder.transcribe.side_effect = RuntimeError('decoder failure')
        with self.assertRaisesRegex(RuntimeError, 'local_whisper_inference_failed'):
            local.transcribe(self.audio)
        self.assertIsNone(local._MODEL)
        self.assertIsNone(local._MODEL_KEY)
        self.decoder.transcribe.side_effect = None
        self.assertEqual(local.transcribe(self.audio)['text'], 'Hello Zoe')
        self.assertEqual(self.loader.call_count, 2)

    def test_invalid_response_evicts_model(self):
        self.decoder.transcribe.return_value = {'text': 123}
        with self.assertRaisesRegex(RuntimeError, 'local_whisper_inference_failed'):
            local.transcribe(self.audio)
        self.assertIsNone(local._MODEL)
        self.assertIsNone(local._MODEL_KEY)

    def test_speaker_rejection_keeps_healthy_cache(self):
        local.transcribe(self.audio)
        self.speaker.side_effect = RuntimeError('speaker_not_matched')
        with self.assertRaisesRegex(RuntimeError, 'speaker_not_matched'):
            local.transcribe(self.audio)
        self.assertIs(local._MODEL, self.decoder)
        self.speaker.side_effect = None
        local.transcribe(self.audio)
        self.loader.assert_called_once()

    def test_bad_audio_releases_admission(self):
        with self.assertRaisesRegex(RuntimeError, 'local_audio_decode_failed'):
            local.transcribe(b'not audio')
        self.loader.assert_not_called()
        self.assertEqual(local.transcribe(self.audio)['text'], 'Hello Zoe')

    def test_busy_rejects_before_decode_and_isolation(self):
        entered = threading.Event()
        release = threading.Event()
        results = []
        def blocked_isolation(pcm):
            entered.set()
            if not release.wait(5):
                raise RuntimeError('test barrier expired')
            return pcm
        self.isolate.side_effect = blocked_isolation
        def run():
            try:
                results.append(local.transcribe(self.audio))
            except Exception as exc:
                results.append(exc)
        thread = threading.Thread(target=run)
        with patch.object(local.subprocess, 'run', wraps=local.subprocess.run) as decode:
            thread.start()
            try:
                self.assertTrue(entered.wait(5))
                with self.assertRaisesRegex(RuntimeError, 'local_whisper_busy'):
                    local.transcribe(self.audio)
                decode.assert_called_once()
                self.isolate.assert_called_once()
                self.speaker.assert_not_called()
            finally:
                release.set()
                thread.join(5)
            self.assertFalse(thread.is_alive())
        self.assertEqual(len(results), 1)
        self.assertIsInstance(results[0], dict)
        self.assertEqual(results[0]['text'], 'Hello Zoe')

    def test_failed_backend_switch_clears_cache(self):
        local.transcribe(self.audio)
        self.config['checkpoint'] = Path('/fixture/other')
        self.loader.side_effect = RuntimeError('load failure')
        with self.assertRaisesRegex(RuntimeError, 'local_whisper_inference_failed'):
            local.transcribe(self.audio)
        self.assertIsNone(local._MODEL)
        self.assertIsNone(local._MODEL_KEY)
        self.loader.side_effect = None
        self.assertEqual(local.transcribe(self.audio)['text'], 'Hello Zoe')
        self.assertEqual(self.loader.call_count, 3)
