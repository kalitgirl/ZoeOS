from __future__ import annotations
from pathlib import Path
import json

# ARKit-compatible facial target names commonly used by Apple face rigs.
ARKIT_BLENDSHAPES = [
    "browDownLeft","browDownRight","browInnerUp","browOuterUpLeft","browOuterUpRight",
    "cheekPuff","cheekSquintLeft","cheekSquintRight",
    "eyeBlinkLeft","eyeBlinkRight","eyeLookDownLeft","eyeLookDownRight",
    "eyeLookInLeft","eyeLookInRight","eyeLookOutLeft","eyeLookOutRight",
    "eyeLookUpLeft","eyeLookUpRight","eyeSquintLeft","eyeSquintRight",
    "eyeWideLeft","eyeWideRight",
    "jawForward","jawLeft","jawOpen","jawRight",
    "mouthClose","mouthDimpleLeft","mouthDimpleRight","mouthFrownLeft","mouthFrownRight",
    "mouthFunnel","mouthLeft","mouthLowerDownLeft","mouthLowerDownRight",
    "mouthPressLeft","mouthPressRight","mouthPucker","mouthRight",
    "mouthRollLower","mouthRollUpper","mouthShrugLower","mouthShrugUpper",
    "mouthSmileLeft","mouthSmileRight","mouthStretchLeft","mouthStretchRight",
    "mouthUpperUpLeft","mouthUpperUpRight",
    "noseSneerLeft","noseSneerRight","tongueOut"
]

def build_arkit_map(existing_targets=None, report_path=None):
    existing_targets = existing_targets or []
    lower = {str(x).lower(): x for x in existing_targets}
    mapping = {}
    missing = []
    for name in ARKIT_BLENDSHAPES:
        hit = lower.get(name.lower())
        if hit is not None:
            mapping[name] = hit
        else:
            missing.append(name)

    report = {
        "schema":"kaliforge3d.arkit.v0.8",
        "target_count":len(ARKIT_BLENDSHAPES),
        "mapped_count":len(mapping),
        "coverage":len(mapping)/len(ARKIT_BLENDSHAPES),
        "mapping":mapping,
        "missing":missing
    }
    if report_path:
        Path(report_path).write_text(json.dumps(report,indent=2))
    return report
