"""Deterministic route playback with grounded style changes and corner stops.

Host must certify the swept animated footprint and turn clearance. Coordinates
are CSS pixels; gait foot offsets remain segment-local, not world-space IK.
"""
from dataclasses import dataclass, replace
import math
from .gait_styles import StyledGait
from .movement_policy import select_movement


def _ease(u):
    return u*u*(3.-2.*u)


def _delta(a, b):
    return (b-a+180.) % 360.-180.


@dataclass(frozen=True)
class PlaybackFrame:
    center: tuple[float, float]
    heading: float
    speed: float
    mode: str
    phase: str
    segment: int
    gait: object


class MovementPlayback:
    def __init__(self, turn_rate=180., acceleration=360.):
        if not all(type(v) in (int,float) and math.isfinite(v) and v > 0 for v in (turn_rate, acceleration)):
            raise ValueError('Invalid motion limits')
        self.turn_rate, self.acceleration = turn_rate, acceleration
        self.segments = ()
        self.end = self.last = 0.
        self.started = False

    def start(self, points, now, *, heading=0., certified_modes=(), **context):
        if not all(type(v) in (int,float) and math.isfinite(v) for v in (now,heading)) or now < self.last:
            raise ValueError('Invalid playback clock or heading')
        if self.started and now < self.end:
            raise RuntimeError('Finish current route before changing gait')
        points = tuple(tuple(p) for p in points)
        choice = select_movement(points, certified_modes=certified_modes, **context)
        if len(points) < 2 or choice.mode == 'idle':
            raise ValueError('No certified travel plan')
        if self.started and points[0] != self.segments[-1][1]:
            raise ValueError('New route must start at previous endpoint')
        if self.started:
            heading = self.segments[-1][3]
        segments = []
        t = now
        for a,b in zip(points,points[1:]):
            d = math.dist(a,b)
            aim = math.degrees(math.atan2(b[1]-a[1],b[0]-a[0])) % 360.
            change = _delta(heading,aim)
            turn = 1.5*abs(change)/self.turn_rate
            # Quintic ease: peak derivative 1.875, peak acceleration < 5.78.
            travel = max(1.875*d/choice.speed, math.sqrt(5.78*d/self.acceleration))
            gait = StyledGait(d,choice.mode)
            settle = .22
            segments.append((a,b,heading,aim,t,turn,travel,settle,gait))
            t += turn+travel+settle
            heading = aim
        self.segments, self.end, self.last = tuple(segments),t,now
        self.started = True
        return choice

    def sample(self, now):
        if not self.started:
            raise RuntimeError('No route')
        if type(now) not in (int,float) or not math.isfinite(now) or now < self.last:
            raise ValueError('Expected monotonic time')
        self.last = now
        for i,(a,b,heading,aim,t,turn,travel,settle,g) in enumerate(self.segments):
            elapsed = now-t
            if elapsed < turn:
                angle = (heading+_delta(heading,aim)*_ease(max(0.,elapsed/turn))) % 360.
                return PlaybackFrame(a,angle,0.,g.mode,'turn',i,g.sample(0.))
            if elapsed < turn+travel:
                u = max(0.,(elapsed-turn)/travel)
                s = u**3*(10.+u*(-15.+6.*u))
                speed = g.length*30.*u*u*(1.-u)**2/travel
                center = tuple(x+(y-x)*s for x,y in zip(a,b))
                return PlaybackFrame(center,aim,speed,g.mode,'travel',i,g.sample(min(g.length,g.length*s)))
            if elapsed < turn+travel+settle or i == len(self.segments)-1:
                u = min(1.,max(0.,(elapsed-turn-travel)/settle))
                pose = g.sample(g.length)
                def finish(f):
                    remaining = g.length-f.forward
                    lift = min(g.profile.lift,remaining*.25)*math.sin(math.pi*u)**2 if 0.<u<1. else 0.
                    return replace(f,forward=f.forward+remaining*_ease(u),lift=lift,contact=lift==0.)
                pose = replace(pose,left=finish(pose.left),right=finish(pose.right))
                return PlaybackFrame(b,aim,0.,g.mode,'settle' if u<1. else 'idle',i,pose)
        raise AssertionError('Unreachable playback state')
