import unittest
import random
import struct
from Zoeanimation.adapters.ltx2.speaker_enrolment import SpeakerEnrolment
from Zoeanimation.adapters.ltx2.speaker_tracking import SpeakerTracker

class AudioLearningTests(unittest.TestCase):
    def test_enrolment_consent_and_clear(self):
        e=SpeakerEnrolment()
        vectors=[(1.,0.)]*3
        with self.assertRaises(ValueError):
            e.enrol(vectors,model_id="test")
        e.enrol(vectors,model_id="test",consent=True)
        self.assertEqual(e.evaluate((1.,0.),model_id="test").status,"candidate_match")
        self.assertEqual(e.evaluate((1.,0.),model_id="other").status,"unknown")
        e.clear()
        self.assertEqual(e.evaluate((1.,0.),model_id="test").status,"unknown")

    def test_tracking_and_overlap(self):
        t=SpeakerTracker("test")
        def observe(v,i,overlap=False):
            return t.observe(v,start=i,end=i+1,model_id="test",overlap=overlap)
        self.assertEqual(observe((1.,0.),0).speaker,"speaker-1")
        self.assertEqual(observe((0.,1.),1).speaker,"speaker-2")
        self.assertIsNone(observe((1.,0.),2,True).speaker)
        self.assertEqual(observe((1.,0.),3).speaker,"speaker-1")

    def test_echo_convergence_and_freeze(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("Optional NumPy unavailable")
        from Zoeanimation.adapters.ltx2.echo_filter import EchoFilter
        f=EchoFilter(taps=32,step=.25)
        rng=random.Random(42)
        history=[0,0,0]
        def frame():
            nonlocal history
            ref=[rng.randrange(-12000,12000,2) for _ in range(320)]
            source=history+ref
            mic=[int(source[i]*.5) for i in range(len(ref))]
            history=source[-3:]
            return struct.pack("<320h",*mic),struct.pack("<320h",*ref)
        for _ in range(40):
            mic,ref=frame()
            f.process(mic,ref,adapt=True)
        mic,ref=frame()
        result=f.process(mic,ref,adapt=False)
        self.assertLess(result.residual_rms,result.input_rms*.1)
        self.assertFalse(result.adapted)
        weights=f.weights.copy()
        mic,ref=frame()
        f.process(mic,ref,adapt=False)
        np.testing.assert_array_equal(weights,f.weights)

if __name__=="__main__":
    unittest.main()
