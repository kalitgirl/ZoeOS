import math
import os
import unittest
from unittest.mock import patch
from zoeos_integration import zoespeech_keyword as kw


class KeywordTests(unittest.TestCase):
    def test_disabled_and_missing_model(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(kw.configuration()["requested"])
        with patch.dict(os.environ, {"ZOEOS_WAKE_BACKEND":"keyword","ZOEOS_WAKE_MODELS":"/missing"}, clear=True):
            self.assertTrue(kw.configuration()["requested"])
            self.assertFalse(kw.configuration()["configured"])
            with self.assertRaisesRegex(kw.WakeError,"wake_not_configured"):
                kw.start()

    def test_gate_ignores_warmup_and_requires_consecutive_scores(self):
        gate = kw.Gate(.65)
        for _ in range(12):
            self.assertFalse(gate.push(.99))
        self.assertFalse(gate.push(.9))
        self.assertFalse(gate.push(.2))
        self.assertFalse(gate.push(.8))
        self.assertTrue(gate.push(.8))
        self.assertFalse(gate.push(.99))

    def test_invalid_scores_and_frames(self):
        for score in [math.nan,math.inf,-.1,1.1]:
            with self.assertRaises(kw.WakeError):
                kw.Gate(.65).push(score)
        for audio in [b"",b"x",b"\0"*10242]:
            with self.assertRaisesRegex(kw.WakeError,"wake_invalid_pcm"):
                kw.append("fake",0,audio)

    def test_invalid_session(self):
        with patch.object(kw,"_ACTIVE",None):
            with self.assertRaisesRegex(kw.WakeError,"wake_session_not_found"):
                kw.append("fake",0,b"\0"*2560)


if __name__ == "__main__":
    unittest.main()
