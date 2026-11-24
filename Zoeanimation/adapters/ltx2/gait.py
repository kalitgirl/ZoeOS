"""Planar procedural foot targets, not a dynamics or collision solver."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class FootTarget:
    x: float
    y: float
    planted: bool

@dataclass(frozen=True)
class GaitFrame:
    left: FootTarget
    right: FootTarget
    pelvis_x: float
    support_x: float

def sample_walk(time: float, stride: float, period: float,
                clearance: float, stance_fraction: float = 0.6) -> GaitFrame:
    """World-space targets, +x forward, +y downward, ground at y=0.
    Stride is distance per full cycle of one foot. No automatic IK approval.
    """
    if not all(math.isfinite(v) for v in (time, stride, period, clearance, stance_fraction)):
        raise ValueError("Non-finite gait input")
    if time < 0 or stride <= 0 or period <= 0 or clearance < 0:
        raise ValueError("Invalid gait dimensions")
    if not 0.5 < stance_fraction < 1:
        raise ValueError("Walking requires overlapping stance phases")
    phase = time / period
    def foot(offset):
        cycle = math.floor(phase + offset)
        p = phase + offset - cycle
        base = (cycle - offset) * stride
        if p < stance_fraction:
            return FootTarget(base, 0.0, True)
        u = (p - stance_fraction) / (1 - stance_fraction)
        smooth = u*u*(3-2*u)
        return FootTarget(base + stride*smooth,
                          -clearance*math.sin(math.pi*u)**2, False)
    left, right = foot(0), foot(0.5)
    contacts = [f.x for f in (left, right) if f.planted]
    return GaitFrame(left, right, (phase - stance_fraction/2)*stride,
                     sum(contacts)/len(contacts))
