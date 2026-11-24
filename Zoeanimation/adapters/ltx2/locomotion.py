"""Continuous speed and phase targets; does not switch rig animations."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class MotionState:
    speed: float = 0.0
    distance: float = 0.0
    cycles: float = 0.0

def advance(state: MotionState, target_speed: float, dt: float,
            stride: float, acceleration: float = 2.0,
            deceleration: float = 3.0) -> MotionState:
    """All lengths use the same caller-defined units; time is seconds."""
    values = (state.speed, state.distance, state.cycles, target_speed,
              dt, stride, acceleration, deceleration)
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Non-finite motion input")
    if min(state.speed, state.distance, state.cycles, target_speed, dt) < 0:
        raise ValueError("Negative motion input")
    if min(stride, acceleration, deceleration) <= 0:
        raise ValueError("Positive stride and acceleration required")
    delta = target_speed - state.speed
    rate = acceleration if delta >= 0 else deceleration
    ramp_time = min(dt, abs(delta) / rate)
    speed = state.speed + math.copysign(rate * ramp_time, delta)
    if ramp_time < dt:
        speed = target_speed
    travel = (state.speed + speed) * ramp_time / 2 + speed * (dt - ramp_time)
    result = MotionState(speed, state.distance + travel, state.cycles + travel / stride)
    if not all(math.isfinite(v) for v in (result.speed, result.distance, result.cycles)):
        raise ValueError("Motion state overflow")
    return result
