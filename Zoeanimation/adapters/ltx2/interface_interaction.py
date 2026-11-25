"""Map explicit UI rectangles to calibrated avatar-local attention and gesture targets.

This module never reads the screen, clicks controls, or moves the avatar. The host
must provide visible element bounds and a calibrated screen-to-avatar transform.
"""
from dataclasses import dataclass
import math
from .staging_route import plan_route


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
    approach_xy: tuple[float, float] | None
    dwell_seconds: float
    route_xy: tuple[tuple[float, float], ...] = ()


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
             avatar_xy: tuple[float, float], footprint_px=None,
             obstacles=(), gap_px=12., dwell_seconds=.45) -> InteractionTarget:
        """avatar_xy and approach_xy are viewport CSS-pixel centre coordinates.

        Without measured footprint geometry, return gaze/point targets only.
        Obstacles are supplied as (x, y, width, height) CSS-pixel rectangles.
        Follow route_xy in order; approach_xy alone is not a safe movement command.
        """
        if not isinstance(element_id, str) or not element_id.strip():
            raise ValueError("Missing interface element id")
        if type(sequence) is not int or sequence <= self.sequence:
            raise ValueError("Stale interface target sequence")
        if not _finite_vector(avatar_xy, 2) or not all(math.isfinite(v) for v in avatar_xy):
            raise ValueError("Invalid avatar position")
        if type(gap_px) not in (int,float) or not math.isfinite(gap_px) or gap_px < 0:
            raise ValueError("Invalid pixel gap")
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
        # Fail closed without measured footprint; never invent a staging position.
        staging = None if footprint_px is None else plan_route(
            self.viewport, avatar_xy, footprint_px, vals,
            obstacles=obstacles, gap=gap_px)
        approach = None if staging is None else staging.center
        self.sequence = sequence
        self.active = element_id
        return InteractionTarget(element_id, gaze, point, approach, dwell_seconds,
                                 () if staging is None else staging.waypoints)

    def clear(self, sequence: int):
        if type(sequence) is not int or sequence <= self.sequence:
            raise ValueError("Stale clear sequence")
        self.sequence = sequence
        self.active = None
