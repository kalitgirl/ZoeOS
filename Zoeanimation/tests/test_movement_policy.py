import unittest
from Zoeanimation.adapters.ltx2.movement_policy import select_movement


class MovementPolicyTests(unittest.TestCase):
    def test_default_walk_and_explicit_running(self):
        route=((0,0),(500,0))
        self.assertEqual(select_movement(route,urgency=1).mode,'walk')
        p=select_movement(route,urgency=1,certified_modes=('walk','run'))
        self.assertEqual(p.mode,'run')
        self.assertEqual(p.speed,300)
        self.assertEqual(p.gait().length,p.distance)

    def test_playful_and_quiet(self):
        route=((0,0),(300,0))
        modes=('walk','skip','tiptoe','run')
        self.assertEqual(select_movement(route,playful=True,certified_modes=modes).mode,'skip')
        self.assertEqual(select_movement(route,playful=True,quiet=True,urgency=1,certified_modes=modes).mode,'tiptoe')

    def test_turns_preclude_airborne_styles(self):
        p=select_movement(((0,0),(300,0),(300,300)),urgency=1,playful=True,
                          certified_modes=('walk','run','skip'))
        self.assertEqual(p.mode,'walk')
        self.assertEqual(p.distance,600)

    def test_short_route_prefers_certified_tiptoe(self):
        p=select_movement(((0,0),(50,0)),certified_modes=('walk','tiptoe'))
        self.assertEqual(p.mode,'tiptoe')

    def test_no_safe_mode_and_empty_route(self):
        self.assertIsNone(select_movement((),certified_modes=()).gait())
        self.assertEqual(select_movement(((0,0),(100,0)),certified_modes=('run',)).mode,'idle')
        self.assertEqual(select_movement(((0,0),)).speed,0)

    def test_invalid_inputs(self):
        for route in (((0,0),(0,0)),((0,0),(float('nan'),0))):
            with self.assertRaises(ValueError): select_movement(route)
        with self.assertRaises(ValueError): select_movement((),urgency=True)
        with self.assertRaises(ValueError): select_movement((),certified_modes=('fly',))
        with self.assertRaises(ValueError): select_movement((),quiet=1)

if __name__=='__main__': unittest.main()
