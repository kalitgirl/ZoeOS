"""Distance-driven walking targets in path coordinates, not mesh deformation.

Forward and lateral offsets are CSS-pixel distances; lift is a provisional
visual height. A renderer must calibrate these against its ground projection.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Foot:
    forward: float
    lateral: float
    lift: float
    contact: bool


@dataclass(frozen=True)
class GaitTargets:
    left: Foot
    right: Foot
    pelvis_lateral: float
    pelvis_lift: float
    left_arm_swing: float
    right_arm_swing: float


def _number(v):
    return type(v) in (int, float) and math.isfinite(v)


def _smooth(u):
    return u*u*(3.-2.*u)


class WalkGait:
    """Alternate swing feet with double support and stationary stance anchors."""
    def __init__(self, length, step=45., stance_width=18., lift=10., sway=3.):
        if not all(_number(v) and v > 0 for v in (length, step, stance_width, lift, sway)):
            raise ValueError("Expected positive finite gait geometry")
        if length > 1e6 or step < 1 or max(step,stance_width,lift,sway) > 1000:
            raise ValueError("Gait geometry outside supported range")
        self.length = length
        self.count = max(1, math.ceil(length/step))
        self.step = length/self.count
        self.width, self.lift, self.sway = stance_width, lift, sway

    def _anchor(self, index):
        return 0. if index < 0 else min(self.length, (index+1.5)*self.step)

    def sample(self, distance):
        if not _number(distance) or not 0 <= distance <= self.length:
            raise ValueError("Distance outside route")
        i = min(self.count-1, int(distance/self.step))
        phase = min(1., max(0., (distance-i*self.step)/self.step))
        if distance == self.length:
            phase = 1.
        u = min(1., max(0., (phase-.1)/.8))
        swing = 0. < u < 1.
        a, b = self._anchor(i-2), self._anchor(i)
        forward = a+(b-a)*_smooth(u)
        height = self.lift*math.sin(math.pi*u)**2 if swing else 0.
        support = self._anchor(i-1)
        half = self.width/2
        if i%2 == 0:
            left, right = Foot(forward,-half,height,not swing), Foot(support,half,0.,True)
            sign = 1.
        else:
            left, right = Foot(support,-half,0.,True), Foot(forward,half,height,not swing)
            sign = -1.
        envelope = math.sin(math.pi*u)**2 if swing else 0.
        arm = sign*20.*envelope
        return GaitTargets(left,right,sign*self.sway*envelope,
                           .2*self.lift*envelope,arm,-arm)
