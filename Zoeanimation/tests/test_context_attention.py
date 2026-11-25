import unittest
from Zoeanimation.adapters.ltx2.context_attention import ContextAttention
from Zoeanimation.adapters.ltx2.gaze_tracking import GazePose

class ContextAttentionTests(unittest.TestCase):
    def test_priority_and_resume(self):
        a=ContextAttention()
        a.request('interface',(.5,0,1),now=0,ttl=4)
        a.request('pointing',(-.5,0,1),now=.1,ttl=2)
        a.request('user',(0,0,1),now=.2,ttl=.5)
        self.assertEqual(a.sample(.3).source,'user')
        self.assertEqual(a.sample(.8).source,'pointing')
        self.assertEqual(a.sample(2.2).source,'interface')
        self.assertEqual(a.sample(4.3).gaze,GazePose())

    def test_refresh_does_not_restart_motion(self):
        a=ContextAttention()
        for i in range(11):
            a.request('user',(.5,0,1),now=i*.02)
        self.assertEqual(a.sample(.2).gaze,a.tracker.destination)

    def test_expiry_independent_of_sampling_frequency(self):
        a,b=ContextAttention(),ContextAttention()
        for c in (a,b):
            c.request('interface',(.5,0,1),now=0,ttl=.5)
        for i in range(1,60):
            a.sample(i*.01)
        self.assertEqual(a.sample(.6),b.sample(.6))

    def test_clear_is_continuous(self):
        a=ContextAttention()
        a.request('user',(.5,0,1),now=0)
        before=a.sample(.1).gaze
        a.clear('user',.1)
        self.assertEqual(a.sample(.1).gaze,before)
        self.assertEqual(a.sample(.31).gaze,GazePose())

    def test_invalid_requests(self):
        a=ContextAttention()
        for source,xyz,ttl in [('unknown',(0,0,1),1),('user',(0,0,0),1),('user',(0,0,1),0)]:
            with self.assertRaises(ValueError):
                a.request(source,xyz,now=0,ttl=ttl)
        self.assertIsNone(a.sample(1).source)
        with self.assertRaises(ValueError):
            a.sample(.9)
