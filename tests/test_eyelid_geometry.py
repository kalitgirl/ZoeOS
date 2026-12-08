import unittest
from zoeos_integration.eyelid_geometry import blink_geometry


class BlinkTests(unittest.TestCase):
    upper = [(0, 5), (5, 1), (10, 5)]
    lower = [(0, 5), (5, 9), (10, 5)]

    def test_neutral(self):
        out = blink_geometry(self.upper, self.lower, 1)
        self.assertEqual(out['upper'], self.upper)
        self.assertEqual(out['lower'], self.lower)

    def test_closed(self):
        out = blink_geometry(self.upper, self.lower, 0)
        self.assertEqual(out['upper'], out['lower'])
        self.assertEqual(out['upper_lash_path'], out['upper'])
        self.assertEqual(out['lower_lash_path'], out['lower'])

    def test_half_open_corners_and_aperture(self):
        out = blink_geometry(self.upper, self.lower, .5)
        self.assertEqual(out['upper'][0], self.upper[0])
        self.assertEqual(out['lower'][-1], self.lower[-1])
        self.assertAlmostEqual(out['lower'][1][1]-out['upper'][1][1], 4)

    def test_invalid(self):
        for value in (float('nan'), True, -1, 2):
            with self.assertRaises(ValueError):
                blink_geometry(self.upper, self.lower, value)
        with self.assertRaises(ValueError):
            blink_geometry(self.lower, self.upper, .5)
