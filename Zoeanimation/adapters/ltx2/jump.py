"""Procedural jump and skip timing targets; no collision or rig execution."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class JumpFrame:
    phase: str
    x: float
    elevation: float
    compression: float

def sample_jump(time: float, distance: float, flight: float,
                gravity: float = 9.81, preparation: float = .18,
                recovery: float = .22, compression: float = .08) -> JumpFrame:
    """Lengths in metres, time in seconds; equal takeoff and landing heights."""
    if not all(math.isfinite(v) for v in (time, distance, flight, gravity, preparation, recovery, compression)):
        raise ValueError("Non-finite jump input")
    if time < 0 or min(flight, gravity, preparation, recovery) <= 0 or compression < 0:
        raise ValueError("Invalid jump parameters")
    if time < preparation:
        return JumpFrame("prepare", 0, 0, compression * math.sin(math.pi*time/preparation)**2)
    t = time - preparation
    if t < flight:
        return JumpFrame("flight", distance*t/flight, gravity*t*(flight-t)/2, 0)
    t -= flight
    if t < recovery:
        return JumpFrame("land", distance, 0, compression*math.sin(math.pi*t/recovery)**2)
    return JumpFrame("complete", distance, 0, 0)

@dataclass(frozen=True)
class SkipPhase:
    lead_leg: str
    phase: str
    progress: float

def sample_skip_phase(time: float, beat: float = .45) -> SkipPhase:
    """Alternating step-hop timing only; no foot trajectories."""
    if not math.isfinite(time) or not math.isfinite(beat) or time < 0 or beat <= 0:
        raise ValueError("Invalid skip timing")
    cycle = time / beat
    index = math.floor(cycle)
    p = cycle - index
    return SkipPhase("left" if index % 2 == 0 else "right",
                     "step" if p < .6 else "hop",
                     p/.6 if p < .6 else (p-.6)/.4)
