import unittest
from Zoeanimation.adapters.ltx2.movement_playback import MovementPlayback


class PlaybackTests(unittest.TestCase):
    def test_corner_stops_and_turns_without_translation(self):
        p=MovementPlayback()
        p.start(((0,0),(100,0),(100,100)),0,certified_modes=('walk',))
        a=p.segments[0]
        t=a[4]+a[5]+a[6]+a[7]
        x=p.sample(t+.1)
        self.assertEqual(x.center,(100,0))
        self.assertEqual(x.speed,0)
        self.assertEqual(x.phase,'turn')
        self.assertTrue(0<x.heading<90)

    def test_route_position_independent_of_sampling(self):
        a,b=MovementPlayback(),MovementPlayback()
        for p in (a,b): p.start(((0,0),(100,0)),0,certified_modes=('walk',))
        for i in range(1,30): a.sample(i*.01)
        self.assertEqual(a.sample(.3),b.sample(.3))

    def test_speed_bound(self):
        p=MovementPlayback()
        choice=p.start(((0,0),(1000,0)),0,certified_modes=('run',),urgency=1)
        self.assertEqual(choice.mode,'run')
        for i in range(101):
            f=p.sample(p.end*i/100)
            self.assertLessEqual(f.speed,choice.speed+1e-8)

    def test_settle_and_grounded_finish(self):
        p=MovementPlayback()
        p.start(((0,0),(100,0)),0,certified_modes=('walk',))
        f=p.sample(p.end+.1)
        self.assertEqual(f.phase,'idle')
        self.assertEqual(f.center,(100,0))
        self.assertTrue(f.gait.left.contact and f.gait.right.contact)
        self.assertEqual(f.gait.left.forward,100)
        self.assertEqual(f.gait.right.forward,100)

    def test_switch_only_at_route_boundary(self):
        p=MovementPlayback()
        p.start(((0,0),(500,0)),0,certified_modes=('run',),urgency=1)
        with self.assertRaises(RuntimeError):
            p.start(((500,0),(550,0)),.1,certified_modes=('tiptoe',))
        t=p.end
        c=p.start(((500,0),(550,0)),t,certified_modes=('tiptoe',))
        self.assertEqual(c.mode,'tiptoe')
        self.assertEqual(p.sample(t).center,(500,0))

    def test_invalid_clock_clearance_and_discontinuous_route(self):
        p=MovementPlayback()
        with self.assertRaises(ValueError): p.start(((0,0),(100,0)),0)
        p.start(((0,0),(100,0)),0,certified_modes=('walk',))
        p.sample(p.end+.1)
        with self.assertRaises(ValueError): p.sample(0)
        with self.assertRaises(ValueError):
            p.start(((0,0),(20,0)),p.last,certified_modes=('walk',))

if __name__=='__main__': unittest.main()
