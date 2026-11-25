import unittest
from Zoeanimation.adapters.ltx2.gait_styles import STYLES, StyledGait


class GaitStyleTests(unittest.TestCase):
    def test_profiles_distinct(self):
        self.assertGreater(STYLES['run'].speed,STYLES['walk'].speed)
        self.assertLess(STYLES['tiptoe'].step,STYLES['walk'].step)
        self.assertEqual(len(set(STYLES.values())),4)

    def test_run_flight(self):
        g=StyledGait(140,'run')
        p=g.sample(g.step*.5)
        self.assertFalse(p.left.contact or p.right.contact)
        self.assertGreater(p.pelvis_lift,0)

    def test_skip_hop_after_landing(self):
        g=StyledGait(110,'skip')
        p=g.sample(g.step*.625)
        self.assertTrue(p.left.contact and p.right.contact)
        p=g.sample(g.step*.8)
        self.assertFalse(p.left.contact or p.right.contact)

    def test_tiptoe_heel_and_support(self):
        g=StyledGait(100,'tiptoe')
        p=g.sample(g.step*.5)
        self.assertGreater(p.right.heel_raise,0)
        self.assertTrue(p.right.contact)
        self.assertEqual(g.sample(g.length).right.heel_raise,0)

    def test_all_modes_grounded_at_end_and_start(self):
        for mode in STYLES:
            g=StyledGait(117,mode)
            for d in (0,g.length):
                p=g.sample(d)
                self.assertTrue(p.left.contact and p.right.contact,mode)
                self.assertEqual(p.pelvis_lift,0)

    def test_step_boundaries_continuous(self):
        for mode in STYLES:
            g=StyledGait(300,mode)
            for i in range(1,g.count):
                d=i*g.step
                a,b=g.sample(d-1e-7),g.sample(d+1e-7)
                self.assertAlmostEqual(a.left.forward,b.left.forward,places=5)
                self.assertAlmostEqual(a.right.forward,b.right.forward,places=5)

    def test_invalid_mode_and_distance(self):
        with self.assertRaises(ValueError): StyledGait(100,'fly')
        with self.assertRaises(ValueError): StyledGait(float('nan'))
        with self.assertRaises(ValueError): StyledGait(100).sample(101)

if __name__=='__main__': unittest.main()
