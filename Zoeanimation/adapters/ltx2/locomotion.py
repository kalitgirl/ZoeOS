"""Time-based waypoint locomotion targets; does not drive a renderer."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class MotionPose:
    x: float
    y: float
    heading_degrees: float
    speed: float
    distance: float
    gait_phase: float
    left_foot_contact: bool
    right_foot_contact: bool
    active: bool


def _finite(v):
    return type(v) in (int, float) and math.isfinite(v)


def _angle_delta(a, b):
    return (b - a + 180.) % 360. - 180.


class WaypointLocomotion:
    """Smooth accelerate/cruise/brake profile over a collision-checked route.

    Route points and positions use viewport CSS pixels. The host must re-plan
    when obstacles or viewport geometry change.
    """
    def __init__(self, max_speed=180., acceleration=360., deceleration=420.,
                 turn_rate=240., stride_length=90.):
        values = (max_speed, acceleration, deceleration, turn_rate, stride_length)
        if not all(_finite(v) and v > 0 for v in values):
            raise ValueError("Motion parameters must be finite and positive")
        self.max_speed, self.acceleration = max_speed, acceleration
        self.deceleration, self.turn_rate = deceleration, turn_rate
        self.stride_length = stride_length
        self.route = ()
        self.lengths = ()
        self.cumulative = ()
        self.total = 0.
        self.start_time = None
        self.initial_heading = 0.
        self.last_time = None
        self.heading = 0.

    def start(self, waypoints, now, heading=0.):
        if not _finite(now) or now < 0 or not _finite(heading):
            raise ValueError("Invalid start time or heading")
        pts = tuple(tuple(p) for p in waypoints)
        if len(pts) < 2 or any(len(p) != 2 or not all(_finite(v) for v in p) for p in pts):
            raise ValueError("Route requires at least two finite 2D waypoints")
        lengths = tuple(math.dist(a, b) for a, b in zip(pts, pts[1:]))
        if any(d <= 1e-6 for d in lengths):
            raise ValueError("Route contains duplicate waypoints")
        cumulative, total = [], 0.
        for d in lengths:
            total += d
            cumulative.append(total)
        self.route, self.lengths = pts, lengths
        self.cumulative, self.total = tuple(cumulative), total
        self.start_time = self.last_time = now
        self.initial_heading = self.heading = heading % 360.

    def _profile(self, elapsed):
        a, b, vmax, length = self.acceleration, self.deceleration, self.max_speed, self.total
        peak = min(vmax, math.sqrt(2. * length * a * b / (a + b)))
        ta, td = peak / a, peak / b
        da, dd = .5 * a * ta * ta, .5 * b * td * td
        cruise_distance = max(0., length - da - dd)
        tc = cruise_distance / peak if peak else 0.
        t = max(0., elapsed)
        if t < ta:
            return .5 * a * t * t, a * t
        if t < ta + tc:
            d = da + peak * (t - ta)
            return d, peak
        if t < ta + tc + td:
            u = t - ta - tc
            return min(length, da + cruise_distance + peak*u - .5*b*u*u), max(0., peak-b*u)
        return length, 0.

    def _point(self, distance):
        if distance >= self.total:
            return self.route[-1], self.route[-1][0]-self.route[-2][0], self.route[-1][1]-self.route[-2][1]
        previous = 0.
        for i, end in enumerate(self.cumulative):
            if distance <= end:
                u = (distance-previous)/self.lengths[i]
                a, b = self.route[i], self.route[i+1]
                return (a[0]+(b[0]-a[0])*u, a[1]+(b[1]-a[1])*u), b[0]-a[0], b[1]-a[1]
            previous = end
        return self.route[-1], 0., 0.

    def sample(self, now):
        if self.start_time is None:
            raise RuntimeError("No route has been started")
        if not _finite(now) or now < self.last_time:
            raise ValueError("Expected monotonic local time")
        elapsed = now-self.start_time
        distance, speed = self._profile(elapsed)
        (x, y), dx, dy = self._point(distance)
        target_heading = math.degrees(math.atan2(dy, dx)) % 360.
        dt = now-self.last_time
        delta = _angle_delta(self.heading, target_heading)
        self.heading = (self.heading + max(-self.turn_rate*dt, min(self.turn_rate*dt, delta))) % 360.
        self.last_time = now
        phase = (distance / self.stride_length) % 1.
        left = phase < .58
        right = phase >= .5 or phase < .08
        active = distance < self.total - 1e-6
        return MotionPose(x, y, self.heading, speed, distance, phase, left, right, active)
