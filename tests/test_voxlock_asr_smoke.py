import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import wave

from modules.ZoeVoiceGen.voxlock_asr_smoke import smoke


class IndependentSmokeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.audio = Path(temp.name) / 'sample.wav'
        self.perf = {'wall_seconds': 0.5, 'decode_seconds': 0.25,
                     'model_load_seconds': 0.1, 'peak_rss_bytes': 1024}

    def wav(self, rate=16000, frames=16000, sample=b'\x00\x00'):
        with wave.open(str(self.audio), 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
            w.writeframes(sample * frames)

    def test_snapshot_and_privacy(self):
        self.wav(sample=b'\x01\x00')
        raw = self.audio.read_bytes()
        def recognize(command, identity, path, *, measured):
            self.assertEqual(path.read_bytes(), raw)
            self.assertNotEqual(path, self.audio)
            self.assertTrue(measured)
            return ['private', 'words'], self.perf
        report = smoke(self.audio, ['worker'], 'native', recognize)
        self.assertEqual(report['audio_sha256'], hashlib.sha256(raw).hexdigest())
        self.assertEqual(report['recognized_words'], 2)
        self.assertEqual(report['wall_real_time_factor'], .5)
        self.assertEqual(report['decode_real_time_factor'], .25)
        self.assertFalse(report['input_silent'])
        self.assertFalse(report['production_ready'])
        self.assertFalse(report['quality_measured'])
        self.assertFalse(report['isolation_evaluated'])
        self.assertNotIn('private', str(report))

    def test_silence_reaches_recognizer(self):
        self.wav()
        recognize = Mock(return_value=(['unexpected'], self.perf))
        report = smoke(self.audio, ['worker'], 'onnx', recognize)
        recognize.assert_called_once()
        self.assertTrue(report['input_silent'])
        self.assertEqual(report['recognized_words'], 1)

    def test_wrong_rate_or_duration(self):
        recognize = Mock()
        for rate, frames in ((8000, 16000), (16000, 15999), (16000, 480001)):
            with self.subTest(rate=rate, frames=frames):
                self.wav(rate, frames)
                with self.assertRaises(ValueError):
                    smoke(self.audio, ['worker'], 'native', recognize)
        recognize.assert_not_called()

    def test_truncated_audio(self):
        self.wav()
        self.audio.write_bytes(self.audio.read_bytes()[:-2])
        with self.assertRaises(ValueError):
            smoke(self.audio, ['worker'], 'native', Mock())

    def test_worker_failure_propagates(self):
        self.wav()
        with self.assertRaises(RuntimeError):
            smoke(self.audio, ['worker'], 'native', Mock(side_effect=RuntimeError))
