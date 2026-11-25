import unittest
from Zoeanimation.adapters.ltx2.gaze_tracking import GazePose, GazeTracker, target


class GazeTrackingTests(unittest.TestCase):
    def test_vergence_and_bounds(self):
        p = target(0,0,1)
        self.assertGreater(p.left_yaw,0)
        self.assertLess(p.right_yaw,0)
        p = target(100,100,.01)
        self.assertLessEqual(abs(p.left_yaw),30)
        self.assertLessEqual(abs(p.right_yaw),30)
        self.assertLessEqual(abs(p.eye_pitch),20)
        self.assertLessEqual(abs(p.head_yaw),40)
        self.assertLessEqual(abs(p.head_pitch),25)

    def test_eyes_lead_head(self):
        t = GazeTracker()
        t.look_at(.5,.1,1,0)
        p = t.sample(.08)
        self.assertAlmostEqual(p.left_yaw,t.destination.left_yaw)
        self.assertLess(p.head_yaw,t.destination.head_yaw)
        self.assertEqual(t.sample(.2),t.destination)

    def test_retarget_and_release(self):
        t = GazeTracker()
        t.look_at(.5,0,1,0)
        p = t.sample(.03)
        t.look_at(-.5,0,1,.03)
        self.assertEqual(p,t.sample(.03))
        t.release(.05)
        self.assertEqual(t.sample(.3),GazePose())

    def test_sampling_frequency_independent(self):
        a,b = GazeTracker(),GazeTracker()
        for t in (a,b):
            t.look_at(.4,.2,1,0)
        for i in range(1,10):
            a.sample(i*.01)
        self.assertEqual(a.sample(.1),b.sample(.1))

    def test_invalid_target_and_clock(self):
        for xyz in ((0,0,0),(0,0,-1),(float('nan'),0,1),(True,0,1)):
            with self.assertRaises(ValueError):
                target(*xyz)
        t = GazeTracker()
        t.sample(1)
        with self.assertRaises(ValueError):
            t.sample(.9)
