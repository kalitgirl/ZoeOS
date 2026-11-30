import tempfile
from pathlib import Path
import unittest
import wave
from unittest.mock import Mock

from modules.ZoeVoiceGen.voxlock_asr_smoke import smoke


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.audio = Path(tmp.name) / 'audio.wav'
        self.write_audio(b'\x01\x00')
        self.perf = dict(wall_seconds=.8, decode_seconds=.2, model_load_seconds=.4, peak_rss_bytes=1024)

    def write_audio(self, sample):
        with wave.open(str(self.audio), 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
            w.writeframes(sample * 16000)

    def test_reference_score_and_privacy(self):
        r = smoke(self.audio, ['worker'], 'model', Mock(return_value=(['hello', 'zoe', 'today'], self.perf)),
                  reference_text='Hello Zoe!')
        self.assertEqual(r['reference_score'], dict(reference_words=2, word_errors=1, word_error_rate=.5))
        self.assertFalse(r['quality_measured'])
        self.assertNotIn('today', str(r))

    def test_unscored_compatibility(self):
        r = smoke(self.audio, ['worker'], 'model', Mock(return_value=(['hello'], self.perf)))
        self.assertNotIn('reference_score', r)

    def test_empty_reference_or_silence_rejected_before_inference(self):
        recognize = Mock()
        with self.assertRaises(ValueError):
            smoke(self.audio, ['worker'], 'model', recognize, reference_text='!!!')
        self.write_audio(b'\x00\x00')
        with self.assertRaises(ValueError):
            smoke(self.audio, ['worker'], 'model', recognize, reference_text='Hello')
        recognize.assert_not_called()
