import unittest
from Zoeanimation.adapters.ltx2.autonomous_blink import AutonomousBlink, apply_blink


class BlinkTests(unittest.TestCase):
    def test_closure_hold_reopen(self):
        b=AutonomousBlink(42)
        self.assertEqual(b.sample(0),0)
        t=b.start
        self.assertAlmostEqual(b.sample(t+.0375),.5)
        self.assertAlmostEqual(b.sample(t+.09),1)
        self.assertAlmostEqual(b.sample(t+.1675),.5)
        self.assertEqual(b.sample(t+.226),0)

    def test_render_frequency_independence(self):
        a,b=AutonomousBlink(9),AutonomousBlink(9)
        a.sample(0); b.sample(0)
        for i in range(1,1200):
            a.sample(i/60)
        self.assertAlmostEqual(a.sample(20),b.sample(20))
        self.assertEqual(a.start,b.start)

    def test_long_suspend_resumes_open(self):
        b=AutonomousBlink(42)
        b.sample(0)
        self.assertEqual(b.sample(3600),0)
        self.assertGreater(b.start,3600)
        with self.assertRaises(ValueError):
            b.sample(3599)

    def test_preserves_speech_and_lashes(self):
        p={"channels":{"blink":.2,"jaw":.8,"lip_seal":.1},
           "lids":{s:{"upper_travel":.17,"lower_travel":.03} for s in ("left","right")},
           "eyelashes":{"visible":True,"attachment":"upper_lid"}}
        q=apply_blink(p,1.)
        self.assertEqual(q["channels"]["jaw"],.8)
        self.assertEqual(q["channels"]["lip_seal"],.1)
        self.assertEqual(q["channels"]["blink"],1.)
        self.assertAlmostEqual(sum(q["lids"]["left"].values()),1.)
        self.assertTrue(q["eyelashes"]["visible"])
        self.assertEqual(p["channels"]["blink"],.2)
        self.assertEqual(apply_blink(p,0.)["channels"]["blink"],.2)

    def test_invalid_closure(self):
        for x in (True,-.1,1.1,float("nan")):
            with self.assertRaises(ValueError):
                apply_blink({},x)


if __name__=="__main__":
    unittest.main()
