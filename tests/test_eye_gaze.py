import math
import unittest
from zoeos_integration.eye_gaze import eye_pose, gaze_offset


class EyeGazeTests(unittest.TestCase):
    def test_neutral(self):
        self.assertEqual(gaze_offset(0, 0, travel_x=20, travel_y=10), (0, 0))

    def test_diagonal_limit(self):
        dx, dy = gaze_offset(1, 1, travel_x=20, travel_y=10)
        self.assertAlmostEqual(math.hypot(dx / 20, dy / 10), 1)

    def test_pupil_and_iris_move_together(self):
        pose = eye_pose(-1, 0, iris_center=(100, 80), travel_x=20, travel_y=10)
        self.assertEqual(pose['iris_center'], (80, 80))
        self.assertEqual(pose['pupil_center'], pose['iris_center'])
        self.assertTrue(pose['clip_to_eyelid_aperture'])
        self.assertTrue(pose['preserve_eyelashes'])
        self.assertFalse(pose['eyelid_transform'])

    def test_invalid_input(self):
        for x in (True, float('nan'), float('inf'), 1.1):
            with self.assertRaises(ValueError):
                gaze_offset(x, 0, travel_x=20, travel_y=10)
        with self.assertRaises(ValueError):
            gaze_offset(0, 0, travel_x=-1, travel_y=10)
