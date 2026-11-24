"""Procedural walking pose targets; not a rig-specific animation."""
from dataclasses import dataclass
import math
from .gait import GaitFrame, sample_walk
from .rig_validation import validate_angle

@dataclass(frozen=True)
class WalkPose:
    gait: GaitFrame
    left_shoulder_flexion: float
    right_shoulder_flexion: float
    elbow_flexion: float
    pelvis_yaw: float
    chest_yaw: float
    head_relative_yaw: float
    pelvis_height_offset: float

def sample_pose(time: float, stride: float, period: float, clearance: float,
                arm_swing: float = 25, torso_twist: float = 5,
                bob: float = 2) -> WalkPose:
    if not all(math.isfinite(v) for v in (arm_swing, torso_twist, bob)):
        raise ValueError("Non-finite pose settings")
    if not 0 <= arm_swing <= 45 or not 0 <= torso_twist <= 15 or bob < 0:
        raise ValueError("Pose settings outside supported range")
    gait = sample_walk(time, stride, period, clearance)
    phase = 2 * math.pi * ((time / period) % 1)
    # Counter-swing relative to the forward-moving opposite leg.
    swing = -arm_swing * math.cos(phase)
    pelvis = torso_twist * math.cos(phase)
    chest = -pelvis
    elbow = 15 + 10 * math.sin(phase)**2
    for side, angle in (("left", swing), ("right", -swing)):
        if not validate_angle(side + "_shoulder", "flexion", angle):
            raise ValueError("Shoulder target exceeds limit")
        if not validate_angle(side + "_elbow", "flexion", elbow):
            raise ValueError("Elbow target exceeds limit")
    return WalkPose(gait, swing, -swing, elbow, pelvis, chest,
                    -(pelvis + chest), bob * math.cos(2 * phase))
