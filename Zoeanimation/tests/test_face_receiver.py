import unittest
from Zoeanimation.adapters.ltx2.face_receiver import FaceReceiver
from Zoeanimation.adapters.ltx2.rig_face_targets import packet
from Zoeanimation.adapters.ltx2.speech_face import SpeechFaceController
from Zoeanimation.adapters.ltx2.viseme import Cue

class FaceReceiverTests(unittest.TestCase):
    def setUp(self):
        self.receiver=FaceReceiver()
        self.controller=SpeechFaceController()
        self.session=self.controller.start((Cue(0,.3,"a"),),.4)

    def frame(self,seq,blink=0):
        return packet(self.controller.frame(self.session,.15,blink=blink),seq)

    def test_ordering(self):
        self.assertTrue(self.receiver.accept(self.frame(2),1))
        self.assertFalse(self.receiver.accept(self.frame(1),1.1))
        self.assertFalse(self.receiver.accept(self.frame(2),1.1))
        self.session=self.controller.start((),.4)
        self.assertTrue(self.receiver.accept(self.frame(0),1.2))
        self.assertEqual(self.receiver.sample(1.2)["session"],self.session)

    def test_timeout(self):
        self.receiver.accept(self.frame(0,1),1)
        self.assertEqual(self.receiver.sample(1.1)["channels"]["blink"],1)
        expired=self.receiver.sample(1.25)
        self.assertFalse(expired["active"])
        self.assertEqual(expired["channels"]["blink"],0)
        self.assertTrue(expired["eyelashes"]["visible"])

    def test_invalid_lashes_and_lid_travel(self):
        p=self.frame(0,1)
        p["eyelashes"]["visible"]=False
        with self.assertRaises(ValueError):
            self.receiver.accept(p,1)
        p=self.frame(0,1)
        p["lids"]["left"]["upper_travel"]=0
        with self.assertRaises(ValueError):
            self.receiver.accept(p,1)
        self.assertFalse(self.receiver.sample(1)["active"])

    def test_copy_isolation(self):
        p=self.frame(0,1)
        self.receiver.accept(p,1)
        p["channels"]["blink"]=0
        a=self.receiver.sample(1)
        a["eyelashes"]["visible"]=False
        self.assertEqual(self.receiver.sample(1)["channels"]["blink"],1)
        self.assertTrue(self.receiver.sample(1)["eyelashes"]["visible"])

if __name__=="__main__":
    unittest.main()
