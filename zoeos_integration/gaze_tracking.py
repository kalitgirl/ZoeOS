"""Renderer-neutral, frame-rate independent target tracking in viewer space."""
from math import exp, hypot, isfinite


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def target_gaze(target, origin, travel):
    """Convert a screen-space target to a bounded unit gaze vector."""
    if target is None:
        return (0.0, 0.0)
    if any(len(p) != 2 or not all(_finite(v) for v in p) for p in (target, origin, travel)) or min(travel) <= 0:
        raise ValueError('invalid_gaze_geometry')
    x, y = ((target[i] - origin[i]) / travel[i] for i in range(2))
    if not all(isfinite(v) for v in (x, y)):
        raise ValueError('invalid_gaze_geometry')
    scale = max(1.0, hypot(x, y))
    return x / scale, y / scale


class GazeTracker:
    def __init__(self):
        self.gaze = (0.0, 0.0)

    def step(self, target, origin, travel, *, dt, reduced_motion=False):
        if not _finite(dt) or not 0 <= dt <= 1 or type(reduced_motion) is not bool:
            raise ValueError('invalid_tracking_step')
        goal = target_gaze(target, origin, travel)
        if reduced_motion:
            self.gaze = (0.0, 0.0)
        else:
            alpha = 1 - exp(-dt / 0.12)
            self.gaze = tuple(a + alpha * (b - a) for a, b in zip(self.gaze, goal))
        return {'gaze_x': self.gaze[0], 'gaze_y': self.gaze[1],
                'head_yaw_degrees': 12 * self.gaze[0],
                'head_pitch_degrees': 8 * self.gaze[1],
                'preserve_eyelashes': True, 'neck_scale': 1.0}
