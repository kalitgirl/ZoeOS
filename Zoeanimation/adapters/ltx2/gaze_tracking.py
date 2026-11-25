"""Bounded eye and head rotation targets in avatar-local coordinates; no neck scaling."""
from dataclasses import dataclass, fields
import math


def clamp(x, limit):
    return max(-limit, min(limit, x))


@dataclass(frozen=True)
class GazePose:
    left_yaw: float = 0.
    right_yaw: float = 0.
    eye_pitch: float = 0.
    head_yaw: float = 0.
    head_pitch: float = 0.


def target(x, y, z, eye_spacing=.064):
    """Metres from eye midpoint: right, up, forward; output degrees."""
    if not all(type(v) in (int,float) and math.isfinite(v) for v in (x,y,z,eye_spacing)) or z <= 0 or not .03 <= eye_spacing <= .1:
        raise ValueError("Invalid gaze target")
    yaw = math.degrees(math.atan2(x,z))
    pitch = math.degrees(math.atan2(y,math.hypot(x,z)))
    hy, hp = clamp(.6*yaw,40), clamp(.6*pitch,25)
    # Rotate target into the head's yaw frame before calculating vergence.
    a = math.radians(hy)
    hx, hz = x*math.cos(a)-z*math.sin(a), x*math.sin(a)+z*math.cos(a)
    return GazePose(clamp(math.degrees(math.atan2(hx+eye_spacing/2,hz)),30),
                    clamp(math.degrees(math.atan2(hx-eye_spacing/2,hz)),30),
                    clamp(pitch-hp,20),hy,hp)


class GazeTracker:
    def __init__(self):
        self.source = self.destination = GazePose()
        self.start = 0.
        self.last = 0.

    def sample(self, now):
        if type(now) not in (int,float) or not math.isfinite(now) or now < self.last:
            raise ValueError("Expected monotonic local time")
        self.last = now
        values = []
        for f in fields(GazePose):
            duration = .20 if f.name.startswith("head_") else .08
            u = min(1., (now-self.start)/duration)
            u = u*u*(3-2*u)
            a,b = getattr(self.source,f.name),getattr(self.destination,f.name)
            values.append(a+(b-a)*u)
        return GazePose(*values)

    def look_at(self, x, y, z, now):
        desired = target(x,y,z)
        self.source = self.sample(now)
        self.destination, self.start = desired, now

    def release(self, now):
        self.source = self.sample(now)
        self.destination, self.start = GazePose(), now
