import unittest
from Zoeanimation.adapters.ltx2.gait_targets import WalkGait


class WalkGaitTests(unittest.TestCase):
    def test_stance_anchor_does_not_slide(self):
        g=WalkGait(180)
        a,b=g.sample(10),g.sample(30)
        self.assertEqual(a.right,b.right)
        self.assertTrue(a.right.contact)
        self.assertFalse(a.left.contact)
        self.assertGreater(b.left.forward,a.left.forward)

    def test_alternates_support(self):
        g=WalkGait(180)
        self.assertTrue(g.sample(22.5).right.contact)
        self.assertTrue(g.sample(67.5).left.contact)
        self.assertFalse(g.sample(67.5).right.contact)

    def test_double_support_at_start_boundaries_and_end(self):
        g=WalkGait(180)
        for d in (0,45,90,135,180):
            p=g.sample(d)
            self.assertTrue(p.left.contact and p.right.contact)
            self.assertEqual(p.left.lift+p.right.lift,0)

    def test_boundary_continuity(self):
        g=WalkGait(180)
        for d in (45,90,135):
            a,b=g.sample(d-1e-6),g.sample(d)
            self.assertAlmostEqual(a.left.forward,b.left.forward)
            self.assertAlmostEqual(a.right.forward,b.right.forward)

    def test_weight_transfer_and_arm_opposition(self):
        g=WalkGait(180)
        a,b=g.sample(22.5),g.sample(67.5)
        self.assertGreater(a.pelvis_lateral,0)
        self.assertLess(b.pelvis_lateral,0)
        self.assertEqual(a.left_arm_swing,-a.right_arm_swing)
        self.assertEqual(g.sample(180).left_arm_swing,0)

    def test_short_route_and_bounds(self):
        g=WalkGait(2)
        for d in (0,.5,1,1.5,2):
            p=g.sample(d)
            for f in (p.left,p.right):
                self.assertTrue(0 <= f.forward <= 2)
                self.assertTrue(0 <= f.lift <= 10)
        self.assertTrue(g.sample(2).left.contact and g.sample(2).right.contact)

    def test_invalid_geometry(self):
        for x in (0,-1,float('nan'),True):
            with self.assertRaises(ValueError): WalkGait(x)
        g=WalkGait(100)
        for x in (-1,101,float('inf')):
            with self.assertRaises(ValueError): g.sample(x)

if __name__=='__main__': unittest.main()
