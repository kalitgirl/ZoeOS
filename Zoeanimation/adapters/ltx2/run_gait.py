"""Kinematic running targets; not a force or collision simulation."""
from dataclasses import dataclass
import math
from .gait import FootTarget

@dataclass(frozen=True)
class RunFrame:
    left: FootTarget
    right: FootTarget
    pelvis_x: float
    airborne: bool
    landing_compression: float

def sample_run(time: float, stride: float, period: float,
               clearance: float, stance_fraction: float = .4,
               compression: float = .06) -> RunFrame:
    if not all(math.isfinite(v) for v in (time, stride, period, clearance,
                                          stance_fraction, compression)):
        raise ValueError("Non-finite running input")
    if time < 0 or stride <= 0 or period <= 0 or clearance < 0 or compression < 0:
        raise ValueError("Invalid running dimensions")
    if not 0 < stance_fraction < .5:
        raise ValueError("Running requires flight intervals")
    phase = time / period
    def foot(offset):
        cycle = math.floor(phase + offset)
        p = phase + offset - cycle
        base = (cycle - offset) * stride
        if p < stance_fraction:
            u = p / stance_fraction
            return FootTarget(base, 0, True), compression * math.sin(math.pi*u)**2
        u = (p - stance_fraction) / (1 - stance_fraction)
        return FootTarget(base + stride*u*u*(3-2*u),
                          -clearance*math.sin(math.pi*u)**2, False), 0.0
    left, lc = foot(0)
    right, rc = foot(.5)
    return RunFrame(left, right, (phase-stance_fraction/2)*stride,
                    not (left.planted or right.planted), max(lc, rc))
