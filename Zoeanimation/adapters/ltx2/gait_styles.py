"""Experimental distance-driven gait styles; no rig or physics integration."""
from dataclasses import dataclass
import math
from types import MappingProxyType


@dataclass(frozen=True)
class Style:
    speed: float
    step: float
    lift: float
    sway: float
    arm: float
    heel: float


STYLES = MappingProxyType({
    "walk": Style(180.,45.,10.,3.,20.,0.),
    "run": Style(300.,70.,18.,2.,35.,0.),
    "skip": Style(220.,55.,16.,4.,30.,0.),
    "tiptoe": Style(85.,25.,6.,2.,8.,.7),
})


@dataclass(frozen=True)
class FootTarget:
    forward: float
    lateral: float
    lift: float
    contact: bool
    heel_raise: float


@dataclass(frozen=True)
class StyleFrame:
    left: FootTarget
    right: FootTarget
    pelvis_lateral: float
    pelvis_lift: float
    arm_left: float
    arm_right: float


def pulse(phase, start, end):
    if not start < phase < end:
        return 0.
    return math.sin(math.pi*(phase-start)/(end-start))**2


class StyledGait:
    def __init__(self, length, mode="walk", stance_width=18.):
        if mode not in STYLES or type(length) not in (int,float) or not math.isfinite(length) or not 0 < length <= 1e6:
            raise ValueError("Invalid route length or gait mode")
        if type(stance_width) not in (int,float) or not math.isfinite(stance_width) or not 0 < stance_width <= 1000:
            raise ValueError("Invalid stance width")
        self.length, self.mode, self.width = length, mode, stance_width
        self.profile = STYLES[mode]
        self.count = max(1, math.ceil(length/self.profile.step))
        self.step = length/self.count

    def _anchor(self, i):
        return 0. if i < 0 else min(self.length,(i+1.5)*self.step)

    def sample(self, distance):
        if type(distance) not in (int,float) or not math.isfinite(distance) or not 0 <= distance <= self.length:
            raise ValueError("Distance outside route")
        i = min(self.count-1, int(distance/self.step))
        phase = min(1.,max(0.,(distance-i*self.step)/self.step))
        if distance == self.length:
            phase = 1.
        end = .6 if self.mode == "skip" else .9
        u = min(1.,max(0.,(phase-.1)/(end-.1)))
        eased = u*u*(3.-2.*u)
        swing = pulse(phase,.1,end)
        # Run has a flight interval during swing. Skip adds a separate hop
        # after the leading foot lands. This is a pose cue, not a dynamics model.
        flight = pulse(phase,.35,.65) if self.mode == "run" else pulse(phase,.65,.95) if self.mode == "skip" else 0.
        p = self.profile
        forward = self._anchor(i-2)+(self._anchor(i)-self._anchor(i-2))*eased
        swing_lift = p.lift*swing + p.lift*.5*flight
        support_lift = p.lift*.5*flight
        # Heel lift is a rotation request, separate from ground contact.
        heel = p.heel*max(swing,pulse(phase,0.,1.))
        half = self.width/2
        sign = 1 if i%2 == 0 else -1
        a = FootTarget(forward,-sign*half,swing_lift,swing_lift==0.,heel)
        b = FootTarget(self._anchor(i-1),sign*half,support_lift,support_lift==0.,heel)
        left,right = (a,b) if sign == 1 else (b,a)
        arm = sign*p.arm*swing
        return StyleFrame(left,right,sign*p.sway*swing,p.lift*(.2*swing+.5*flight),arm,-arm)
