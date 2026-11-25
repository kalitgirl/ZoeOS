"""Map explicit UI rectangles to calibrated avatar-local attention and gesture targets.

This module never reads the screen, clicks controls, or moves the avatar. The host
must provide visible element bounds and a calibrated screen-to-avatar transform.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class ScreenCalibration:
    origin: tuple[float, float, float]
    horizontal: tuple[float, float, float]
    vertical: tuple[float, float, float]


@dataclass(frozen=True)
class InteractionTarget:
    element_id: str
    gaze_xyz: tuple[float, float, float]
    point_xyz: tuple[float, float, float]
    approach_xy: tuple[float, float]
    dwell_seconds: float


def _finite_vector(v, n):
    return isinstance(v, (tuple, list)) and len(v) == n and all(
        type(x) in (int, float) and math.isfinite(x) for x in v
    )


def _add(a, b, scale=1.):
    return tuple(a[i] + b[i] * scale for i in range(3))


class InterfaceInteractionPlanner:
    def __init__(self, calibration: ScreenCalibration, viewport: tuple[int, int]):
        if not _finite_vector(calibration.origin, 3) or not _finite_vector(calibration.horizontal, 3) or not _finite_vector(calibration.vertical, 3):
            raise ValueError("Invalid screen calibration")
        if not isinstance(viewport, (tuple, list)) or len(viewport) != 2 or any(type(v) is not int or v <= 0 for v in viewport):
            raise ValueError("Invalid viewport")
        self.calibration = calibration
        self.viewport = tuple(viewport)
        self.active = None
        self.sequence = -1

    def plan(self, element_id: str, rect: Rect, *, sequence: int,
             avatar_xy: tuple[float, float], safe_margin=.08,
             dwell_seconds=.45) -> InteractionTarget:
        if not isinstance(element_id, str) or not element_id.strip():
            raise ValueError("Missing interface element id")
        if type(sequence) is not int or sequence <= self.sequence:
            raise ValueError("Stale interface target sequence")
        if not _finite_vector(avatar_xy, 2) or not all(math.isfinite(v) for v in avatar_xy):
            raise ValueError("Invalid avatar position")
        if not math.isfinite(safe_margin) or not 0 <= safe_margin <= .5:
            raise ValueError("Invalid safe margin")
        if not math.isfinite(dwell_seconds) or not .1 <= dwell_seconds <= 5:
            raise ValueError("Invalid dwell duration")
        w, h = self.viewport
        vals = (rect.x, rect.y, rect.width, rect.height)
        if not all(type(v) in (int, float) and math.isfinite(v) for v in vals):
            raise ValueError("Invalid element rectangle")
        if rect.width <= 0 or rect.height <= 0 or rect.x < 0 or rect.y < 0 or rect.x+rect.width > w or rect.y+rect.height > h:
            raise ValueError("Element rectangle outside viewport")
        # Aim at the visible element centre, expressed in calibrated screen coordinates.
        u = (rect.x + rect.width/2) / w
        v = (rect.y + rect.height/2) / h
        origin = self.calibration.origin
        gaze = _add(_add(origin, self.calibration.horizontal, u), self.calibration.vertical, 1-v)
        if gaze[2] <= 0:
            raise ValueError("Calibrated target is behind the avatar")
        # Pointing target is kept separate from gaze; host rig maps this to the arm.
        point = gaze
        # Choose a nearby staging position beside the target, never inside the element plane.
        approach = (avatar_xy[0] + max(safe_margin, .08),
                    avatar_xy[1])
        self.sequence = sequence
        self.active = element_id
        return InteractionTarget(element_id, gaze, point, approach, dwell_seconds)

    def clear(self, sequence: int):
        if type(sequence) is not int or sequence <= self.sequence:
            raise ValueError("Stale clear sequence")
        self.sequence = sequence
        self.active = None
