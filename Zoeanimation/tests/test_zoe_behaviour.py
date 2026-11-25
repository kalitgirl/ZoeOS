import unittest
from Zoeanimation.adapters.ltx2.zoe_behaviour import ZoeBehaviour
from Zoeanimation.adapters.ltx2.viseme import Cue
from Zoeanimation.adapters.ltx2.expression import PRESETS

class ZoeBehaviourTests(unittest.TestCase):
    def test_speech_blink_and_attention_are_composed(self):
        z=ZoeBehaviour(blink_seed=4)
        s=z.start_speech((Cue(0,.2,"a"),),.4)
        z.look_at("user",(0,0,1),0,ttl=2)
        z.update(s,.1,.1,expression=PRESETS["happy"])
        out=z.update(s,.1,.2,expression=PRESETS["happy"])
        self.assertTrue(out["face"]["eyelashes"]["visible"])
        self.assertEqual(out["attention"].source,"user")
        self.assertGreater(out["face"]["channels"]["jaw"],0)
        self.assertGreater(out["face"]["channels"]["smile"],0)

    def test_pause_silences_mouth_but_keeps_expression(self):
        z=ZoeBehaviour(blink_seed=2)
        s=z.start_speech((Cue(0,.2,"a"),),.4)
        z.update(s,.1,.1,playing=False,expression=PRESETS["happy"])
        out=z.update(s,.1,.2,playing=False,expression=PRESETS["happy"])
        self.assertEqual(out["face"]["channels"]["jaw"],0)
        self.assertGreater(out["face"]["channels"]["smile"],0)

    def test_stale_speech_session_has_no_output(self):
        z=ZoeBehaviour()
        s=z.start_speech((),.4)
        z.start_speech((),.4)
        self.assertIsNone(z.update(s,.1,.1))

    def test_attention_priority_does_not_change_lips(self):
        z=ZoeBehaviour(blink_seed=5)
        s=z.start_speech((Cue(0,.2,"a"),),.4)
        z.look_at("interface",(.5,0,1),0)
        a=z.update(s,.1,.1)
        z.look_at("user",(0,0,1),.11)
        b=z.update(s,.1,.11)
        self.assertEqual(a["face"]["channels"]["jaw"],b["face"]["channels"]["jaw"])
        self.assertEqual(b["attention"].source,"user")

if __name__=="__main__":
    unittest.main()
