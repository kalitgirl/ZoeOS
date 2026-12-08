import os
import unittest
from pathlib import Path
import importlib.util

@unittest.skipUnless(importlib.util.find_spec("numpy"), "optional MFCC dependencies")
class MFCCWakeTests(unittest.TestCase):
    def feed(self,d):
        import numpy as np
        for block in [np.zeros(1280,dtype=np.int16)]*5 + [np.full(1280,3500,dtype=np.int16)]*8 + [np.zeros(1280,dtype=np.int16)]*5:
            if d.push(block): return True
        return False

    def test_requires_confirmation(self):
        from zoeos_integration.zoespeech_mfcc_wake import Detector
        self.assertFalse(self.feed(Detector(lambda x:.99,lambda x:False)))
        self.assertTrue(self.feed(Detector(lambda x:.99,lambda x:True)))

    def test_below_threshold(self):
        from zoeos_integration.zoespeech_mfcc_wake import Detector
        self.assertFalse(self.feed(Detector(lambda x:.1,lambda x:self.fail("unexpected confirmation"))))

    def test_silence_and_invalid_frame(self):
        import numpy as np
        from zoeos_integration.zoespeech_mfcc_wake import Detector
        d=Detector(lambda x:self.fail("silence"),lambda x:True)
        for _ in range(200):
            self.assertFalse(d.push(np.zeros(1280,dtype=np.int16)))
        with self.assertRaises(ValueError): d.push(np.zeros(1))

    def test_phrase(self):
        from zoeos_integration.zoespeech_mfcc_wake import phrase
        self.assertTrue(phrase("Hey, Zoe!"))
        self.assertFalse(phrase("Hey Zoe send"))
        self.assertFalse(phrase("Hey Joey"))

    @unittest.skipUnless(os.environ.get("ZOEOS_TEST_MFCC_MODEL"), "provision verified optional model")
    def test_real_model_load(self):
        from zoeos_integration.zoespeech_mfcc_wake import load,trusted
        path=Path(os.environ["ZOEOS_TEST_MFCC_MODEL"])
        self.assertTrue(trusted(path))
        self.assertFalse(self.feed(load(path,verify=lambda x:False)))

if __name__=="__main__":
    unittest.main()
