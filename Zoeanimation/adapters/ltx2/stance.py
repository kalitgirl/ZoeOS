"""Planar static stance planning; no dynamic physics or mesh integration."""
from dataclasses import dataclass
import math
from .leg_ik import solve_leg, LegSolution, support_margin_1d
from .rig_validation import validate_angle

@dataclass(frozen=True)
class Stance:
    pelvis_height: float
    left: LegSolution
    right: LegSolution
    support_margin: float

def plan_stance(pelvis_x: float, desired_height: float,
                left_contact: tuple[float, float],
                right_contact: tuple[float, float],
                thigh: float, shin: float,
                com_x: float, min_height: float,
                max_height: float) -> Stance | None:
    """Contacts are fixed world coordinates (+y downward).
    Pelvis y is -height relative to the caller's ground origin.
    COM is supplied by caller; support is a point-contact approximation.
    """
    values = (pelvis_x, desired_height, *left_contact, *right_contact,
              thigh, shin, com_x, min_height, max_height)
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Non-finite stance input")
    if not 0 < min_height <= max_height or thigh <= 0 or shin <= 0:
        raise ValueError("Invalid stance dimensions")
    margin = support_margin_1d(com_x, (left_contact[0], right_contact[0]))
    if margin < 0:
        return None
    preferred = min(max_height, max(min_height, desired_height))
    candidates = [preferred] + [
        min_height + (max_height - min_height) * i / 128 for i in range(129)
    ]
    for height in sorted(candidates, key=lambda h: abs(h - preferred)):
        left = solve_leg(left_contact[0] - pelvis_x, left_contact[1] + height, thigh, shin)
        right = solve_leg(right_contact[0] - pelvis_x, right_contact[1] + height, thigh, shin)
        if all(solution.reachable and solution.knee_within_limits
               and validate_angle(side + "_hip", "flexion", solution.hip_degrees)
               for side, solution in (("left", left), ("right", right))):
            return Stance(height, left, right, margin)
    return None
