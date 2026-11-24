"""Facial control targets only; no mesh or eyelash visibility changes."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class Gaze:
    left_yaw: float
    right_yaw: float
    pitch: float
    head_pitch: float

def target_gaze(x: float, y: float, z: float, eye_spacing: float = .064) -> Gaze:
    """Metres relative to eye midpoint, +x right, +y up, +z forward."""
    if not all(math.isfinite(v) for v in (x,y,z,eye_spacing)) or z <= 0 or eye_spacing <= 0:
        raise ValueError("Invalid forward gaze target")
    def clamp(v, limit):
        return max(-limit,min(limit,v))
    pitch = math.degrees(math.atan2(y,math.hypot(x,z)))
    head = clamp(pitch*.6,25)
    return Gaze(clamp(math.degrees(math.atan2(x+eye_spacing/2,z)),30),
                clamp(math.degrees(math.atan2(x-eye_spacing/2,z)),30),
                clamp(pitch-head,20),head)

@dataclass(frozen=True)
class Blink:
    closure: float
    eyelashes_visible: bool = True

def sample_blink(elapsed: float, duration: float = .18) -> Blink:
    """Continuous closure from open to closed to open; lashes stay enabled."""
    if not all(math.isfinite(v) for v in (elapsed,duration)) or duration <= 0:
        raise ValueError("Invalid blink timing")
    if elapsed <= 0 or elapsed >= duration:
        return Blink(0)
    return Blink(math.sin(math.pi*elapsed/duration)**2)
