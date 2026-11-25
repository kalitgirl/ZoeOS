import unittest
from Zoeanimation.adapters.ltx2.locomotion import WaypointLocomotion

class LocomotionTests(unittest.TestCase):
    def test_accelerates_and_brakes_to_route_end(self):
        m=WaypointLocomotion(max_speed=100,acceleration=100,deceleration=100)
        m.start(((0,0),(1000,0)),0)
        p0=m.sample(0); p1=m.sample(.5); p2=m.sample(1.5); p3=m.sample(20)
        self.assertEqual(p0.speed,0)
        self.assertGreater(p1.speed,p0.speed)
        self.assertEqual(p2.speed,100)
        self.assertEqual(p3.x,1000)
        self.assertEqual(p3.speed,0)
        self.assertFalse(p3.active)

    def test_follows_multiple_waypoints(self):
        m=WaypointLocomotion(max_speed=100,acceleration=100,deceleration=100)
        m.start(((0,0),(100,0),(100,100)),0)
        p=m.sample(1.6)
        self.assertAlmostEqual(p.x,100)
        self.assertGreater(p.y,0)

    def test_heading_turn_is_rate_limited(self):
        m=WaypointLocomotion(turn_rate=90)
        m.start(((0,0),(0,100)),0,heading=0)
        p=m.sample(.2)
        self.assertAlmostEqual(p.heading_degrees,18)

    def test_gait_phase_and_contacts_are_bounded(self):
        m=WaypointLocomotion(stride_length=80)
        m.start(((0,0),(500,0)),0)
        p=m.sample(.5)
        self.assertGreaterEqual(p.gait_phase,0)
        self.assertLess(p.gait_phase,1)
        self.assertIsInstance(p.left_foot_contact,bool)
        self.assertIsInstance(p.right_foot_contact,bool)

    def test_time_sampling_is_monotonic(self):
        m=WaypointLocomotion(); m.start(((0,0),(100,0)),1)
        m.sample(2)
        with self.assertRaises(ValueError): m.sample(1.9)

    def test_rejects_invalid_routes(self):
        m=WaypointLocomotion()
        for route in [(),((0,0),),((0,0),(0,0)),((0,0),(float('nan'),1))]:
            with self.assertRaises(ValueError): m.start(route,0)

    def test_sampling_rate_does_not_change_position(self):
        a,b=WaypointLocomotion(),WaypointLocomotion()
        for m in (a,b): m.start(((0,0),(500,0)),0)
        for i in range(1,50): a.sample(i*.01)
        self.assertEqual(a.sample(.5).x,b.sample(.5).x)

if __name__=='__main__': unittest.main()
