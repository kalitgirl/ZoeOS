import unittest
from Zoeanimation.adapters.ltx2.speech_face import SpeechFaceController
from Zoeanimation.adapters.ltx2.expression import PRESETS
from Zoeanimation.adapters.ltx2.viseme import Cue

class SpeechFaceTests(unittest.TestCase):
    def test_vowel_and_lip_seal(self):
        c=SpeechFaceController()
        s=c.start((Cue(0,.2,"m"),Cue(.2,.4,"a")),.5)
        closed=c.frame(s,.1,expression=PRESETS["happy"])
        self.assertEqual(closed.articulation.mouth.seal,1)
        self.assertEqual(closed.articulation.mouth.jaw,0)
        self.assertAlmostEqual(c.frame(s,.3).articulation.mouth.jaw,.85)

    def test_lashes_persist_during_blink(self):
        c=SpeechFaceController()
        s=c.start((Cue(0,.2,"a"),),.3)
        f=c.frame(s,.1,blink=1.,expression=PRESETS["happy"])
        self.assertEqual(f.face.eyelid_closure,1.)
        self.assertTrue(f.face.eyelashes_visible)
        self.assertGreater(f.articulation.mouth.jaw,0)

    def test_pause_and_stale_sessions(self):
        c=SpeechFaceController()
        s=c.start((Cue(0,.2,"a"),),.3)
        self.assertFalse(c.frame(s,.1,playing=False).speaking)
        self.assertEqual(c.frame(s,.1,playing=False).articulation.mouth.jaw,0)
        self.assertTrue(c.frame(s,.1).speaking)
        newer=c.start((),.3)
        self.assertIsNone(c.frame(s,.1))
        self.assertFalse(c.stop(s))
        self.assertFalse(c.frame(newer,.3).speaking)

if __name__=="__main__":
    unittest.main()
