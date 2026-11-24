"""Validate normalized rig metadata, not mesh geometry or animation quality."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class Joint:
    name: str
    parent: str | None

# Canonical semantic names, independent of exporter bone names.
REQUIRED = {"pelvis": None, "spine": "pelvis", "chest": "spine",
            "neck": "chest", "head": "neck"}
LIMITS = {}
for side in ("left", "right"):
    def key(name):
        return side + "_" + name
    for child, parent in (("shoulder", "chest"), ("upper_arm", key("shoulder")),
                          ("elbow", key("upper_arm")), ("forearm", key("elbow")),
                          ("wrist", key("forearm")), ("hand", key("wrist")),
                          ("hip", "pelvis"), ("thigh", key("hip")),
                          ("knee", key("thigh")), ("shin", key("knee")),
                          ("ankle", key("shin")), ("foot", key("ankle"))):
        REQUIRED[key(child)] = parent
    for finger in ("index", "middle", "ring", "little", "thumb"):
        parent = key("hand")
        segments = (("mcp", 55), ("ip", 80)) if finger == "thumb" else (
            ("mcp", 90), ("pip", 110), ("dip", 90))
        for segment, maximum in segments:
            name = key(finger + "_" + segment)
            REQUIRED[name] = parent
            LIMITS[(name, "flexion")] = (0, maximum)
            parent = name
    for joint, axis, low, high in (
        ("wrist", "flexion", -70, 80), ("wrist", "deviation", -20, 35),
        ("elbow", "flexion", -10, 150), ("forearm", "twist", -90, 90),
        ("shoulder", "flexion", -45, 180), ("shoulder", "abduction", 0, 180),
        # Provisional normalized limits; positive flexion/abduction,
        # positive internal hip rotation and ankle dorsiflexion.
        ("hip", "flexion", -20, 120),
        ("hip", "abduction", -30, 45),
        ("hip", "rotation", -45, 40),
        ("knee", "flexion", -5, 140),
        ("ankle", "flexion", -50, 20),
        ("foot", "inversion", -15, 35)):
        LIMITS[(key(joint), axis)] = (low, high)

def validate_hierarchy(joints: list[Joint]) -> tuple[str, ...]:
    errors = []
    parents = {}
    for joint in joints:
        if not joint.name or joint.name in parents:
            errors.append("Invalid or duplicate joint: " + joint.name)
        parents[joint.name] = joint.parent
    for name, expected in REQUIRED.items():
        if name not in parents:
            errors.append("Missing joint: " + name)
        elif parents[name] != expected:
            errors.append("Incorrect parent: " + name)
    for name in parents:
        seen = set()
        node = name
        while node is not None:
            if node in seen:
                errors.append("Cycle at: " + name)
                break
            if node not in parents:
                errors.append("Missing ancestor: " + name)
                break
            seen.add(node)
            node = parents[node]
        else:
            if "pelvis" not in seen:
                errors.append("Disconnected joint: " + name)
    return tuple(errors)

def validate_angle(joint: str, axis: str, degrees: float) -> bool:
    """Check a normalized signed angle; unknown axes are not approved."""
    bounds = LIMITS.get((joint, axis))
    return (bounds is not None and type(degrees) in (int, float)
            and math.isfinite(degrees) and bounds[0] <= degrees <= bounds[1])
