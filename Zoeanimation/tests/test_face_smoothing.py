import unittest
from Zoeanimation.adapters.ltx2.face_smoothing import SmoothFaceReceiver, neutral


def packet(seq, blink=1., jaw=.8, session=1):
    p=neutral()
    p.update(version=1,type="semantic_face",session=session,sequence=seq,
             position_seconds=0.,speaking=True)
    p["channels"].update(blink=blink,jaw=jaw)
    p["lids"]={k:{"upper_travel":blink*.85,"lower_travel":blink*.15} for k in ("left","right")}
    return p


class FaceSmoothingTests(unittest.TestCase):
    def test_smooth_start_and_full_closure(self):
        r=SmoothFaceReceiver()
        r.accept(packet(0),0.)
        self.assertEqual(r.sample(0.)["channels"]["blink"],0.)
        self.assertAlmostEqual(r.sample(.02)["channels"]["blink"],.5)
        p=r.sample(.04)
        self.assertEqual(p["channels"]["blink"],1.)
        self.assertTrue(p["eyelashes"]["visible"])
        self.assertAlmostEqual(sum(p["lids"]["left"].values()),1.)

    def test_retarget_without_jump(self):
        r=SmoothFaceReceiver()
        r.accept(packet(0),0.)
        before=r.sample(.02)
        r.accept(packet(1,0.,0.),.02)
        self.assertEqual(before,r.sample(.02))
        self.assertAlmostEqual(r.sample(.06)["channels"]["jaw"],0.)

    def test_timeout_gradual_recovery(self):
        r=SmoothFaceReceiver()
        r.accept(packet(0),0.)
        p=r.sample(.25)
        self.assertFalse(p["active"])
        self.assertEqual(p["channels"]["blink"],1.)
        p=r.sample(.31)
        self.assertAlmostEqual(p["channels"]["blink"],.5)
        self.assertAlmostEqual(sum(p["lids"]["right"].values()),.5)
        self.assertTrue(p["eyelashes"]["visible"])
        self.assertAlmostEqual(r.sample(.37)["channels"]["jaw"],0.)

    def test_stale_packet_does_not_extend_timeout(self):
        r=SmoothFaceReceiver()
        r.accept(packet(2),0.)
        self.assertFalse(r.accept(packet(1),.2))
        self.assertFalse(r.sample(.25)["active"])
        with self.assertRaises(ValueError):
            r.sample(.24)

    def test_sampling_frequency_independent(self):
        a,b=SmoothFaceReceiver(),SmoothFaceReceiver()
        for r in (a,b):
            r.accept(packet(0),0.)
        for i in range(1,20):
            a.sample(i*.001)
        self.assertEqual(a.sample(.02),b.sample(.02))

if __name__=="__main__":
    unittest.main()
