"""Provisional gait parameters, normalized to leg length; no rig execution."""
from dataclasses import dataclass, fields
from types import MappingProxyType
import math

@dataclass(frozen=True)
class GaitProfile:
    speed: float
    stride: float
    clearance: float
    stance_fraction: float
    arm_swing: float
    torso_twist: float
    bob: float

PROFILES = MappingProxyType({
    "idle": GaitProfile(0, .65, 0, 1, 0, 0, 0),
    "tiptoe": GaitProfile(.45, .45, .08, .72, 8, 2, .015),
    "walk": GaitProfile(1.3, .85, .10, .60, 25, 5, .025),
    "run": GaitProfile(3, 1.35, .24, .40, 40, 9, .07),
    "skip": GaitProfile(1.8, 1.05, .30, .45, 35, 7, .09),
})

def blend(source: str, destination: str, progress: float) -> GaitProfile:
    """Smoothstep interpolation of parameters, not skeletal poses or contacts."""
    if not math.isfinite(progress) or not 0 <= progress <= 1:
        raise ValueError("Progress must be finite and between zero and one")
    a, b = PROFILES[source], PROFILES[destination]
    u = progress * progress * (3 - 2 * progress)
    return GaitProfile(*(getattr(a, f.name) + (getattr(b, f.name) -
                         getattr(a, f.name)) * u for f in fields(GaitProfile)))

def walking_sampler_supported(profile: GaitProfile) -> bool:
    """Existing walking sampler cannot represent idle or aerial phases."""
    return profile.speed > 0 and .5 < profile.stance_fraction < 1
