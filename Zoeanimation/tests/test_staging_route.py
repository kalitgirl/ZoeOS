import math
import unittest
from Zoeanimation.adapters.ltx2.staging_route import plan_route
from Zoeanimation.adapters.ltx2.staging import _hits, plan_staging


class StagingRouteTests(unittest.TestCase):
    def test_direct_matches_staging(self):
        args=((1000,800),(100,400),(100,100),(700,350,100,100))
        route=plan_route(*args)
        self.assertEqual(route.center,plan_staging(*args).center)
        self.assertEqual(route.waypoints,(args[1],route.center))

    def test_detour_preserves_full_body_clearance(self):
        args=((1000,800),(100,400),(100,100),(700,350,100,100))
        wall=(400,200,50,400)
        route=plan_route(*args,obstacles=(wall,))
        self.assertIsNotNone(route)
        self.assertGreater(len(route.waypoints),2)
        boxes=((338,138,512,662),(638,288,862,512))
        for a,b in zip(route.waypoints,route.waypoints[1:]):
            self.assertFalse(any(_hits(a,b,box) for box in boxes))
        for x,y in route.waypoints:
            self.assertTrue(50 <= x <= 950 and 50 <= y <= 750)
        self.assertAlmostEqual(route.distance,sum(math.dist(a,b) for a,b in zip(route.waypoints,route.waypoints[1:])))

    def test_wall_to_viewport_edges_is_impassable(self):
        self.assertIsNone(plan_route((1000,800),(100,400),(100,100),
            (700,350,100,100),obstacles=((400,0,50,800),)))

    def test_overlap_returns_no_route(self):
        self.assertIsNone(plan_route((1000,800),(450,400),(100,100),(400,350,200,100)))

    def test_route_is_deterministic(self):
        args=((1000,800),(100,400),(100,100),(700,350,100,100))
        a=plan_route(*args,obstacles=((400,200,50,400),))
        self.assertEqual(a,plan_route(*args,obstacles=((400,200,50,400),)))

    def test_capacity_and_bad_geometry(self):
        args=((1000,800),(100,400),(100,100),(700,350,100,100))
        with self.assertRaises(ValueError):
            plan_route(*args,obstacles=((300,0,10,10),)*33)
        with self.assertRaises(ValueError):
            plan_route(*args,obstacles=((float('nan'),0,10,10),))
        with self.assertRaises(ValueError):
            plan_route(*args,gap=-1)

    def test_already_staged(self):
        r=plan_route((1000,800),(637,400),(100,100),(700,350,100,100))
        self.assertEqual(r.waypoints,((637,400),))
        self.assertEqual(r.distance,0.)

if __name__=='__main__':
    unittest.main()
