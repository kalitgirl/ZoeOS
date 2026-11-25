import unittest
from Zoeanimation.adapters.ltx2.interface_interaction import (
    InterfaceInteractionPlanner, Rect, ScreenCalibration
)

class InterfaceInteractionTests(unittest.TestCase):
    def setUp(self):
        self.planner=InterfaceInteractionPlanner(
            ScreenCalibration((-.3,-.2,1.),(.6,0,0),(0,.4,0)),(1000,800))

    def test_maps_element_centre_to_calibrated_space(self):
        p=self.planner.plan("paragraph-1",Rect(100,200,400,100),
                            sequence=1,avatar_xy=(0,0))
        self.assertAlmostEqual(p.gaze_xyz[0],-.18)
        self.assertAlmostEqual(p.gaze_xyz[1],.1)
        self.assertGreater(p.gaze_xyz[2],0)
        self.assertEqual(p.point_xyz,p.gaze_xyz)

    def test_approach_stays_outside_element_plane(self):
        p=self.planner.plan("button",Rect(800,700,100,80),
                            sequence=1,avatar_xy=(500,740),footprint_px=(80,80))
        self.assertEqual(p.approach_xy,(747,740))
        self.assertEqual(p.dwell_seconds,.45)

    def test_no_measured_footprint_means_no_move(self):
        p=self.planner.plan("button",Rect(800,700,100,80),
                            sequence=1,avatar_xy=(500,740))
        self.assertIsNone(p.approach_xy)

    def test_obstacle_blocks_approach(self):
        p=self.planner.plan("button",Rect(800,700,100,80),
                            sequence=1,avatar_xy=(500,740),footprint_px=(80,80),
                            obstacles=((600,0,50,800),))
        self.assertIsNone(p.approach_xy)

    def test_rejects_out_of_viewport_rectangles(self):
        for r in (Rect(-1,0,10,10),Rect(990,0,20,10),
                  Rect(0,0,0,10),Rect(0,790,10,20)):
            with self.assertRaises(ValueError):
                self.planner.plan("bad",r,sequence=1,avatar_xy=(0,0))

    def test_rejects_stale_targets_and_clears(self):
        self.planner.plan("first",Rect(0,0,10,10),sequence=2,avatar_xy=(0,0))
        with self.assertRaises(ValueError):
            self.planner.plan("old",Rect(0,0,10,10),sequence=2,avatar_xy=(0,0))
        self.planner.clear(3)
        self.assertIsNone(self.planner.active)
        with self.assertRaises(ValueError):
            self.planner.clear(2)

    def test_requires_explicit_calibration_and_bounds(self):
        with self.assertRaises(ValueError):
            InterfaceInteractionPlanner(ScreenCalibration((0,0,0),(0,0,0),(0,0,0)),(0,800))
        with self.assertRaises(ValueError):
            self.planner.plan("",Rect(0,0,10,10),sequence=1,avatar_xy=(0,0))
        with self.assertRaises(ValueError):
            self.planner.plan("x",Rect(0,0,10,10),sequence=1,avatar_xy=(0,0),dwell_seconds=0)

    def test_detour_exposes_complete_route(self):
        p=self.planner.plan("button",Rect(700,350,100,100),
                            sequence=1,avatar_xy=(100,400),footprint_px=(100,100),
                            obstacles=((400,200,50,400),))
        self.assertGreater(len(p.route_xy),2)
        self.assertEqual(p.route_xy[0],(100,400))
        self.assertEqual(p.route_xy[-1],p.approach_xy)

if __name__ == '__main__':
    unittest.main()
