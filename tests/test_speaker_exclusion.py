import os
import sys
import tempfile
import types
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from zoeos_integration import zoespeech_speaker as speaker


class ExclusionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.owner = root/'owner.wav'; self.zoe = root/'zoe.wav'; self.weights = root/'weights.pt'
        self.weights.write_bytes(b'mock weights')
        self.write(self.owner, 1000); self.write(self.zoe, 2000)
        self.env = dict(ZOEOS_SPEAKER_FILTER='1', ZOEOS_SPEAKER_REFERENCE=str(self.owner),
                        ZOEOS_SPEAKER_WEIGHTS=str(self.weights), ZOEOS_SPEAKER_EXCLUSION_REFERENCE=str(self.zoe))
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, self.env, clear=True).start()
        patch.object(speaker.importlib.util, 'find_spec', return_value=object()).start()
        patch.object(speaker, '_CACHE', None).start()
        self.loads = 0
        outer = self
        class Encoder:
            def __init__(self, **kwargs): outer.loads += 1
            def embed_utterance(self, pcm):
                value = round(float(pcm[0])*32768)
                return {1000:[1.,0.], 2000:[0.,1.], 3000:[1.,1.],
                        4000:[.8,.6], 5000:[1.,.95], 6000:[.95,1.],
                        7000:[-1.,0.], 8000:[0.,0.]}[value]
        fake = types.ModuleType('resemblyzer')
        fake.VoiceEncoder = Encoder
        fake.preprocess_wav = lambda pcm, source_sr: pcm
        patch.dict(sys.modules, {'resemblyzer':fake}).start()

    def write(self, path, value):
        with wave.open(str(path),'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
            w.writeframes(self.audio(value, 5))

    def audio(self, value, seconds=1):
        return value.to_bytes(2,'little',signed=True)*16000*seconds

    def match(self, value): return speaker.match(self.audio(value))

    def test_owner_clear_margin_accepted(self):
        self.assertIsNone(self.match(1000)); self.assertIsNone(self.match(4000))
        self.assertEqual(self.loads,1)

    def test_zoe_reference_rejected(self):
        with self.assertRaisesRegex(RuntimeError,'speaker_not_matched'): self.match(2000)

    def test_ambiguous_high_similarity_rejected(self):
        os.environ['ZOEOS_SPEAKER_THRESHOLD']='0.70'
        with self.assertRaisesRegex(RuntimeError,'speaker_not_matched'): self.match(5000)

    def test_other_speaker_rejected(self):
        with self.assertRaisesRegex(RuntimeError,'speaker_not_matched'): self.match(7000)

    def test_legacy_single_reference_preserved(self):
        del os.environ['ZOEOS_SPEAKER_EXCLUSION_REFERENCE']; os.environ['ZOEOS_SPEAKER_THRESHOLD']='0.70'
        self.assertFalse(speaker.configuration()['exclusion_requested']); self.assertIsNone(self.match(5000))

    def test_exclusion_missing_or_invalid_margin_fails_closed(self):
        for margin in ('nan','0','0.51','bad'):
            os.environ['ZOEOS_SPEAKER_EXCLUSION_MARGIN']=margin
            self.assertFalse(speaker.configuration()['configured'])
            with self.assertRaisesRegex(RuntimeError,'speaker_filter_not_configured'): self.match(1000)
        os.environ['ZOEOS_SPEAKER_EXCLUSION_MARGIN']='0.1'; self.zoe.unlink()
        self.assertFalse(speaker.configuration()['configured'])

    def test_identical_reference_rejected(self):
        self.write(self.zoe,1000)
        with self.assertRaisesRegex(RuntimeError,'speaker_filter_failed'): self.match(1000)
        self.assertIsNone(speaker._CACHE)

    def test_cache_refresh_on_exclusion_change(self):
        self.match(1000); self.write(self.zoe,6000)
        with self.assertRaisesRegex(RuntimeError,'speaker_not_matched'):
            self.match(5000)
        self.assertEqual(self.loads,2)
        del os.environ['ZOEOS_SPEAKER_EXCLUSION_REFERENCE']; self.match(1000)
        self.assertEqual(self.loads,3)

    def test_invalid_exclusion_embedding_not_cached(self):
        self.write(self.zoe,8000)
        with self.assertRaisesRegex(RuntimeError,'speaker_filter_failed'): self.match(1000)
        self.assertIsNone(speaker._CACHE)

    def test_disabled_ignores_exclusion_and_no_authentication(self):
        os.environ['ZOEOS_SPEAKER_FILTER']='0'; self.zoe.unlink()
        config=speaker.configuration()
        self.assertFalse(config['authentication']); self.assertFalse(config['exclusion_requested'])
        self.assertIsNone(speaker.match(b'')); self.assertEqual(self.loads,0)


if __name__=='__main__': unittest.main()
