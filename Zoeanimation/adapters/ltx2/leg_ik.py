"""Calibrated planar two-bone IK reference; does not replace the live rig."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class LegSolution:
    knee: tuple[float, float]
    ankle: tuple[float, float]
    flexion_degrees: float
    residual: float
    reachable: bool


def _point(p):
    if not isinstance(p, (tuple, list)) or len(p) != 2 or any(
        type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 1e6 for v in p
    ):
        raise ValueError('Invalid planar joint coordinate')
    return tuple(p)


def solve_leg(hip, target, thigh, shin, bend_sign, *, min_flex=3., max_flex=140.):
    """Preserve bone lengths and calibrated knee side in a 2D projection.

    bend_sign selects the signed cross product of hip-to-ankle and hip-to-knee;
    it must be measured from the intended pose, not inferred from limb name.
    Flexion is zero at extension. A clamped ankle is not a planted contact.
    """
    hip, target = _point(hip), _point(target)
    if not all(type(v) in (int, float) and math.isfinite(v) for v in (thigh, shin, min_flex, max_flex)):
        raise ValueError('Invalid leg parameters')
    if not (1 <= thigh <= 10000 and 1 <= shin <= 10000 and 0 < min_flex <= max_flex < 180):
        raise ValueError('Invalid bone lengths or flexion limits')
    if type(bend_sign) is not int or bend_sign not in (-1, 1):
        raise ValueError('Explicit calibrated bend sign required')
    dx, dy = target[0]-hip[0], target[1]-hip[1]
    requested = math.hypot(dx, dy)
    if requested < 1e-9:
        raise ValueError('Undefined hip-to-target direction')
    ux, uy = dx/requested, dy/requested
    def reach(flex):
        # Stable equivalent of the law of cosines near full flexion.
        return math.hypot(thigh-shin, 2*math.sqrt(thigh*shin)*math.cos(math.radians(flex)/2))
    near, far = reach(max_flex), reach(min_flex)
    d = min(far, max(near, requested))
    along = (thigh*thigh-shin*shin+d*d)/(2*d)
    perpendicular = bend_sign*math.sqrt(max(0., thigh*thigh-along*along))
    knee = (hip[0]+ux*along-uy*perpendicular, hip[1]+uy*along+ux*perpendicular)
    ankle = (hip[0]+ux*d, hip[1]+uy*d)
    cosine = (d*d-thigh*thigh-shin*shin)/(2*thigh*shin)
    flex = math.degrees(math.acos(max(-1., min(1., cosine))))
    residual = math.dist(ankle, target)
    return LegSolution(knee, ankle, flex, residual, near <= requested <= far)
