import unittest
from Zoeanimation.adapters.ltx2.staging import plan_staging


class StagingTests(unittest.TestCase):
    def test_nearest_safe_side(self):
        p=plan_staging((1000,800),(100,400),(100,200),(400,350,200,100))
        self.assertEqual(p.side,'left')
        self.assertEqual(p.center,(337,400))

    def test_edge_target(self):
        p=plan_staging((1000,800),(400,400),(100,200),(0,350,100,100))
        self.assertEqual(p.side,'right')
        self.assertEqual(p.center,(163,400))

    def test_wall_blocks_all_straight_paths(self):
        self.assertIsNone(plan_staging((1000,800),(100,400),(100,100),
            (700,350,100,100),obstacles=((400,0,50,800),)))

    def test_start_overlaps_target(self):
        self.assertIsNone(plan_staging((1000,800),(450,400),(100,100),(400,350,200,100)))

    def test_start_outside(self):
        with self.assertRaises(ValueError):
            plan_staging((1000,800),(10,400),(100,200),(400,350,200,100))

    def test_invalid_geometry(self):
        for rect in ((-1,0,10,10),(0,0,0,10),(0,0,float('nan'),10)):
            with self.assertRaises(ValueError):
                plan_staging((1000,800),(100,400),(100,100),rect)

    def test_blocked_nearest_candidate_uses_other_side(self):
        p=plan_staging((1000,800),(100,150),(80,80),(400,350,200,100),
                       obstacles=((310,330,60,140),))
        self.assertIsNotNone(p)
        self.assertEqual(p.side,'above')

if __name__=='__main__':
    unittest.main()
