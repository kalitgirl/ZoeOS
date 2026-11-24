import math
import unittest
from zoeos_integration.gaze_tracking import GazeTracker, target_gaze


class GazeTrackingTests(unittest.TestCase):
    def test_target_bounds(self):
        self.assertAlmostEqual(math.hypot(*target_gaze((500, 500), (0, 0), (100, 100))), 1)

    def test_frame_rate_independence(self):
        a, b = GazeTracker(), GazeTracker()
        for _ in range(10):
            a.step((100, 0), (0, 0), (100, 100), dt=.01)
        b.step((100, 0), (0, 0), (100, 100), dt=.1)
        self.assertAlmostEqual(a.gaze[0], b.gaze[0])

    def test_release_returns_to_centre(self):
        a = GazeTracker()
        before = a.step((100, 0), (0, 0), (100, 100), dt=.1)
        after = a.step(None, (0, 0), (100, 100), dt=.1)
        self.assertLess(after['gaze_x'], before['gaze_x'])
        self.assertEqual(after['neck_scale'], 1)
        self.assertTrue(after['preserve_eyelashes'])

    def test_reduced_motion(self):
        a = GazeTracker()
        result = a.step((100, 0), (0, 0), (100, 100), dt=.1, reduced_motion=True)
        self.assertEqual(result['gaze_x'], 0)
        self.assertEqual(result['head_yaw_degrees'], 0)

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            target_gaze((1, 2), (0, 0), (0, 1))
        with self.assertRaises(ValueError):
            GazeTracker().step((1, 2), (0, 0), (1, 1), dt=float('nan'))
