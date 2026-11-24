"""Pure planar leg IK foundation; no mesh or runtime integration."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class LegSolution:
    hip_degrees: float
    knee_degrees: float
    reachable: bool
    knee_within_limits: bool

def solve_leg(x: float, y: float, thigh: float, shin: float) -> LegSolution:
    """Target relative to hip, +x forward, +y downward; knee bends backwards."""
    if not all(math.isfinite(v) for v in (x, y, thigh, shin)):
        raise ValueError("Non-finite leg input")
    if thigh <= 0 or shin <= 0:
        raise ValueError("Bone lengths must be positive")
    distance = math.hypot(x, y)
    if distance == 0 or distance < abs(thigh - shin) or distance > thigh + shin:
        return LegSolution(0, 0, False, False)
    cosine = (distance**2 - thigh**2 - shin**2) / (2 * thigh * shin)
    knee = math.acos(max(-1.0, min(1.0, cosine)))
    hip = math.atan2(x, y) + math.atan2(shin * math.sin(knee),
                                       thigh + shin * math.cos(knee))
    knee_deg = math.degrees(knee)
    return LegSolution(math.degrees(hip), knee_deg, True, knee_deg <= 140)

def support_margin_1d(com: float, contacts: tuple[float, ...]) -> float:
    """Signed distance to support interval edge, in caller's length units."""
    if not contacts or not all(math.isfinite(v) for v in (com, *contacts)):
        raise ValueError("Finite centre of mass and contacts required")
    return min(com - min(contacts), max(contacts) - com)
