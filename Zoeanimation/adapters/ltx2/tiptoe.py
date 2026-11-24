"""Planar toe-contact geometry; requires rig-specific ankle and toe mapping."""
from dataclasses import dataclass
import math
from .gait import sample_walk, FootTarget
from .rig_validation import validate_angle

@dataclass(frozen=True)
class TiptoeFoot:
    toe: FootTarget
    ankle_x: float
    ankle_y: float
    plantarflexion: float

def toe_pivot(toe: FootTarget, foot_length: float,
              plantarflexion: float) -> TiptoeFoot:
    if not all(math.isfinite(v) for v in (toe.x, toe.y, foot_length, plantarflexion)):
        raise ValueError("Non-finite foot geometry")
    if foot_length <= 0 or not 0 <= plantarflexion <= 50:
        raise ValueError("Invalid toe pivot geometry")
    if not validate_angle("left_ankle", "flexion", -plantarflexion):
        raise ValueError("Ankle target exceeds configured limit")
    angle = math.radians(plantarflexion)
    return TiptoeFoot(toe, toe.x-foot_length*math.cos(angle),
                      toe.y-foot_length*math.sin(angle), plantarflexion)

def sample_tiptoe(time: float, stride: float, period: float,
                  clearance: float, foot_length: float,
                  heel_angle: float = 30) -> tuple[TiptoeFoot, TiptoeFoot]:
    gait = sample_walk(time, stride, period, clearance, stance_fraction=.72)
    return tuple(toe_pivot(foot, foot_length, heel_angle)
                 for foot in (gait.left, gait.right))
