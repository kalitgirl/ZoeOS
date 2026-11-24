import unittest
import numpy as np
from zoeos_integration.zoespeech_prosody import analyse, validated


def tone(hz, seconds=1, gain=.2):
    return gain*np.sin(2*np.pi*hz*np.arange(int(seconds*16000))/16000)


def pcm(x):
    return (x*32767).astype('<i2').tobytes()


class ProsodyTests(unittest.TestCase):
    def test_pitch(self):
        for hz in (100,180,250):
            result=analyse(pcm(tone(hz)))
            self.assertAlmostEqual(result['pitch_hz'],hz,delta=4)
            self.assertLess(result['pitch_spread_hz'],4)

    def test_silence(self):
        result=analyse(pcm(np.zeros(16000)))
        self.assertIsNone(result['pitch_hz'])
        self.assertEqual(result['active_fraction'],0)
        self.assertEqual(result['pause_count'],0)

    def test_internal_pause_and_pace(self):
        x=np.r_[np.zeros(3200),tone(180,.8),np.zeros(4800),tone(180,.8),np.zeros(3200)]
        result=analyse(pcm(x),'one two three four')
        self.assertEqual(result['pause_count'],1)
        self.assertAlmostEqual(result['words_per_min'],240/2.3,delta=.2)

    def test_noise_has_no_pitch(self):
        x=np.random.default_rng(17).normal(0,.04,16000)
        self.assertIsNone(analyse(pcm(x))['pitch_hz'])

    def test_loudness(self):
        quiet=analyse(pcm(tone(180,gain=.1)))
        loud=analyse(pcm(tone(180,gain=.2)))
        self.assertAlmostEqual(loud['rms_dbfs']-quiet['rms_dbfs'],6,delta=.2)

    def test_invalid_input(self):
        for x in (b'',b'abc',b'\0'*(2*16000*61)):
            with self.assertRaises(ValueError): analyse(x)

    def test_client_schema(self):
        result=analyse(pcm(tone(180)))
        self.assertEqual(validated(result),result)
        for override in ({'pitch_hz':float('nan')},{'duration_s':99},{'emotion':'sad'},{'pause_count':True},{'pitch_hz':None}):
            self.assertIsNone(validated({**result,**override}))


if __name__=='__main__':
    unittest.main()
