"""Heading targets in degrees; positive yaw turns clockwise in caller coordinates."""
from dataclasses import dataclass
import math

def wrap(angle: float) -> float:
    if not math.isfinite(angle):
        raise ValueError("Non-finite heading")
    return (angle + 180) % 360 - 180

@dataclass(frozen=True)
class Heading:
    body: float = 0
    head_relative: float = 0

def advance_heading(state: Heading, target: float, dt: float,
                    body_rate: float = 120, head_rate: float = 180,
                    head_limit: float = 60) -> Heading:
    if not all(math.isfinite(v) for v in (state.body, state.head_relative,
                                          target, dt, body_rate, head_rate, head_limit)):
        raise ValueError("Non-finite turning input")
    if dt < 0 or min(body_rate, head_rate) <= 0 or not 0 <= head_limit <= 90:
        raise ValueError("Invalid turning settings")
    if abs(state.head_relative) > head_limit:
        raise ValueError("Initial head exceeds limit")
    def step(delta, maximum):
        return max(-maximum, min(maximum, delta))
    body = wrap(state.body + step(wrap(target-state.body), body_rate*dt))
    desired_head = step(wrap(target-body), head_limit)
    head = state.head_relative + step(desired_head-state.head_relative, head_rate*dt)
    return Heading(body, head)
