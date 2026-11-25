"""Select a certified gait at route boundaries; never authorise a collision route."""
from dataclasses import dataclass
import math
from .gait_styles import STYLES, StyledGait


@dataclass(frozen=True)
class MovementChoice:
    mode: str
    distance: float
    speed: float
    reason: str

    def gait(self):
        return None if self.mode == 'idle' else StyledGait(self.distance, self.mode)


def select_movement(waypoints, *, urgency=0., playful=False, quiet=False,
                    certified_modes=('walk',)):
    """Choose once per route. Host certifies footprint clearance per allowed mode.

    Coordinates are CSS pixels. Empty/single-point routes are stationary.
    A mode must be certified by the host, including its animated footprint.
    No mid-stride transitions or collision validation are performed here.
    """
    if type(urgency) not in (int, float) or not math.isfinite(urgency) or not 0 <= urgency <= 1:
        raise ValueError('Invalid urgency')
    if type(playful) is not bool or type(quiet) is not bool:
        raise ValueError('Invalid context flags')
    modes = frozenset(certified_modes)
    if not modes <= STYLES.keys():
        raise ValueError('Unknown certified mode')
    points = tuple(tuple(p) for p in waypoints)
    if len(points) > 137 or any(len(p) != 2 or any(type(v) not in (int,float) or not math.isfinite(v) or abs(v) > 1e6 for v in p) for p in points):
        raise ValueError('Invalid route geometry')
    lengths = tuple(math.dist(a,b) for a,b in zip(points,points[1:]))
    distance = sum(lengths)
    if any(d <= 1e-6 for d in lengths) or distance > 1e6:
        raise ValueError('Invalid route length')
    if distance == 0:
        return MovementChoice('idle',0.,0.,'no travel')
    # Airborne gaits are restricted to single-segment routes for now.
    direct = len(points) == 2
    if quiet:
        preferences = ('tiptoe','walk')
    elif direct and urgency >= .8 and distance >= 350:
        preferences = ('run','walk','tiptoe')
    elif direct and playful and distance >= 180:
        preferences = ('skip','walk','tiptoe')
    elif distance <= 75:
        preferences = ('tiptoe','walk')
    else:
        preferences = ('walk','tiptoe')
    for mode in preferences:
        if mode in modes:
            return MovementChoice(mode,distance,STYLES[mode].speed,'certified context selection')
    return MovementChoice('idle',distance,0.,'no suitable certified gait')
