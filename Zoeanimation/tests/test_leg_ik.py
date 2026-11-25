import math
import unittest
from Zoeanimation.adapters.ltx2.leg_ik import solve_leg


class LegIKTests(unittest.TestCase):
    def assert_lengths(self, p, hip, thigh, shin):
        self.assertAlmostEqual(math.dist(hip,p.knee),thigh,places=7)
        self.assertAlmostEqual(math.dist(p.knee,p.ankle),shin,places=7)

    def test_reachable_unequal_bones(self):
        p=solve_leg((10,20),(40,160),100,90,1)
        self.assertTrue(p.reachable)
        self.assertAlmostEqual(p.residual,0.)
        self.assert_lengths(p,(10,20),100,90)

    def test_mirrored_bend_signs(self):
        a,b=(solve_leg((0,0),(0,150),100,100,s) for s in (1,-1))
        self.assertLess(a.knee[0],0)
        self.assertGreater(b.knee[0],0)
        self.assertAlmostEqual(a.knee[0],-b.knee[0])
        self.assertEqual(a.ankle,b.ankle)

    def test_far_target_never_stretches(self):
        p=solve_leg((0,0),(0,500),100,90,1)
        self.assertFalse(p.reachable)
        self.assertGreater(p.residual,300)
        self.assertAlmostEqual(p.flexion_degrees,3.)
        self.assert_lengths(p,(0,0),100,90)

    def test_near_target_respects_flexion_limit(self):
        p=solve_leg((0,0),(0,1),100,90,-1,max_flex=120.)
        self.assertFalse(p.reachable)
        self.assertAlmostEqual(p.flexion_degrees,120.)
        self.assert_lengths(p,(0,0),100,90)

    def test_no_branch_flip_over_target_sweep(self):
        for sign in (-1,1):
            for degree in range(-60,61,3):
                t=(150*math.sin(math.radians(degree)),150*math.cos(math.radians(degree)))
                p=solve_leg((0,0),t,100,100,sign)
                cross=t[0]*p.knee[1]-t[1]*p.knee[0]
                self.assertGreater(cross*sign,0)
                self.assert_lengths(p,(0,0),100,100)

    def test_invalid_geometry(self):
        for args in [((0,0),(0,0),100,90,1),((0,0),(0,100),0,90,1),
                     ((0,0),(0,100),100,90,0),((0,0),(0,100),100,90,True),
                     ((0,0),(float('nan'),100),100,90,1)]:
            with self.assertRaises(ValueError): solve_leg(*args)
        with self.assertRaises(ValueError): solve_leg((0,0),(0,100),100,90,1,min_flex=150)

if __name__=='__main__': unittest.main()
