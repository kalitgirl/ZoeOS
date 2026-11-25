import json
import unittest
from dataclasses import replace
from Zoeanimation.adapters.ltx2.rig_face_targets import packet
from Zoeanimation.adapters.ltx2.speech_face import SpeechFaceController
from Zoeanimation.adapters.ltx2.viseme import Cue
from Zoeanimation.adapters.ltx2.expression import PRESETS

class RigFaceTargetsTests(unittest.TestCase):
    def test_closed_lids_and_lash_attachment(self):
        controller = SpeechFaceController()
        session = controller.start((Cue(0,.2,"a"),),.3)
        frame = controller.frame(session,.1,blink=1.)
        p = packet(frame,0)
        self.assertAlmostEqual(p["lids"]["left"]["upper_travel"] +
                               p["lids"]["left"]["lower_travel"],1.)
        self.assertEqual(p["lids"]["left"],p["lids"]["right"])
        self.assertEqual(p["eyelashes"],{"visible":True,"attachment":"upper_lid"})
        self.assertAlmostEqual(p["channels"]["jaw"],.85)
        self.assertEqual(json.loads(json.dumps(p,allow_nan=False)),p)

    def test_open_and_paused(self):
        controller = SpeechFaceController()
        session = controller.start((Cue(0,.2,"a"),),.3)
        p = packet(controller.frame(session,.1,playing=False),2)
        self.assertEqual(p["lids"]["right"]["upper_travel"],0)
        self.assertEqual(p["channels"]["jaw"],0)
        self.assertFalse(p["speaking"])

    def test_invalid_packet(self):
        controller = SpeechFaceController()
        session = controller.start((),.3)
        frame = controller.frame(session,0,expression=PRESETS["happy"])
        with self.assertRaises(ValueError):
            packet(frame,-1)
        with self.assertRaises(ValueError):
            packet(replace(frame,face=replace(frame.face,eyelashes_visible=False)),0)
        with self.assertRaises(ValueError):
            packet(replace(frame,position=float("nan")),0)

if __name__=="__main__":
    unittest.main()
