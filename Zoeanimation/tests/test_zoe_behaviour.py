import unittest
from Zoeanimation.adapters.ltx2.zoe_behaviour import ZoeBehaviour
from Zoeanimation.adapters.ltx2.viseme import Cue
from Zoeanimation.adapters.ltx2.expression import PRESETS

class ZoeBehaviourTests(unittest.TestCase):
    def test_speech_blink_and_attention_are_composed(self):
        z=ZoeBehaviour(blink_seed=4)
        s=z.start_speech((Cue(0,.2,"a"),),.4)
        z.look_at("user",(0,0,1),0,ttl=2)
        z.ingest(s,.1,.1,expression=PRESETS["happy"])
        out=z.sample(.2)
        self.assertTrue(out["face"]["eyelashes"]["visible"])
        self.assertEqual(out["attention"].source,"user")
        self.assertGreater(out["face"]["channels"]["jaw"],0)
        self.assertGreater(out["face"]["channels"]["smile"],0)

    def test_pause_silences_mouth_but_keeps_expression(self):
        z=ZoeBehaviour(blink_seed=2)
        s=z.start_speech((Cue(0,.2,"a"),),.4)
        z.update(s,.1,.1,expression=PRESETS["happy"])
        z.sample(.2)
        out=z.update(s,.1,.21,playing=False,expression=PRESETS["happy"])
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
        b=z.sample(.11)
        self.assertEqual(a["face"]["channels"]["jaw"],b["face"]["channels"]["jaw"])
        self.assertEqual(b["attention"].source,"user")

    def test_idle_blinks_without_speech(self):
        z=ZoeBehaviour(blink_seed=4)
        z.sample(0)
        t=z.blink.start
        z.look_at("interface",(.4,0,1),t,ttl=1)
        out=z.sample(t+.09)
        self.assertEqual(out["face"]["channels"]["blink"],1.)
        self.assertEqual(out["face"]["channels"]["jaw"],0.)
        self.assertTrue(out["face"]["eyelashes"]["visible"])
        self.assertEqual(out["attention"].source,"interface")

    def test_stop_and_new_session_clear_mouth(self):
        z=ZoeBehaviour()
        s=z.start_speech((Cue(0,.2,"a"),),.4)
        self.assertAlmostEqual(z.update(s,.1,.1)["face"]["channels"]["jaw"],.85)
        self.assertTrue(z.stop_speech(s))
        self.assertEqual(z.sample(.11)["face"]["channels"]["jaw"],0)
        s=z.start_speech((Cue(0,.2,"a"),),.4)
        z.update(s,.1,.12)
        z.start_speech((),.4)
        self.assertEqual(z.sample(.13)["face"]["channels"]["jaw"],0)

    def test_frequent_updates_have_unique_sequence_and_no_mouth_lag(self):
        z=ZoeBehaviour()
        s=z.start_speech((Cue(0,.2,"a"),Cue(.2,.4,"m")),.5)
        z.ingest(s,.1,0)
        self.assertTrue(z.ingest(s,.3,.0001))
        out=z.sample(.0001)["face"]["channels"]
        self.assertEqual(out["lip_seal"],1)
        self.assertEqual(out["jaw"],0)

    def test_timeout_clears_mouth_and_clock_is_monotonic(self):
        z=ZoeBehaviour()
        s=z.start_speech((Cue(0,.2,"a"),),.4)
        z.ingest(s,.1,0)
        self.assertAlmostEqual(z.sample(.24)["face"]["channels"]["jaw"],.85)
        self.assertEqual(z.sample(.25)["face"]["channels"]["jaw"],0)
        with self.assertRaises(ValueError):
            z.ingest(s,.1,.2)

if __name__=="__main__":
    unittest.main()
