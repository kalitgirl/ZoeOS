"""Independent, seeded blink scheduling and semantic pose composition."""
import math
import random
from copy import deepcopy


def _ease(u):
    u = max(0., min(1., u))
    return u*u*(3-2*u)


class AutonomousBlink:
    CLOSE = .075
    HOLD = .035
    OPEN = .115
    DURATION = CLOSE + HOLD + OPEN

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.last = None
        self.start = None

    def sample(self, now):
        if type(now) not in (int, float) or not math.isfinite(now) or now < 0 or (self.last is not None and now < self.last):
            raise ValueError("Expected monotonic local seconds")
        if self.start is None or now-self.last > 60:
            # On long suspension, resume with open eyes, not queued blinks.
            self.start = now+self.rng.uniform(2.5,6.)
        self.last = now
        while now >= self.start+self.DURATION:
            self.start += self.DURATION+self.rng.uniform(2.5,6.)
        t = now-self.start
        if t <= 0:
            return 0.
        if t < self.CLOSE:
            return _ease(t/self.CLOSE)
        if t < self.CLOSE+self.HOLD:
            return 1.
        return 1.-_ease((t-self.CLOSE-self.HOLD)/self.OPEN)


def apply_blink(pose, closure):
    """Overlay on an already validated semantic pose; preserve all speech channels."""
    if type(closure) not in (int,float) or not math.isfinite(closure) or not 0 <= closure <= 1:
        raise ValueError("Invalid blink closure")
    result = deepcopy(pose)
    base = result["channels"]["blink"]
    combined = max(base,closure)
    delta = combined-base
    result["channels"]["blink"] = combined
    for lid in result["lids"].values():
        lid["upper_travel"] += delta*.85
        lid["lower_travel"] += delta*.15
    result["eyelashes"] = {"visible":True,"attachment":"upper_lid"}
    return result
