"""Semantic face packet; requires a separately calibrated renderer adapter."""
import math
from .speech_face import FaceFrame

def packet(frame: FaceFrame, sequence: int) -> dict:
    if type(sequence) is not int or sequence < 0:
        raise ValueError("Invalid frame sequence")
    if type(frame.session) is not int or frame.session <= 0:
        raise ValueError("Invalid speech session")
    if not math.isfinite(frame.position) or frame.position < 0:
        raise ValueError("Invalid playhead")
    if type(frame.speaking) is not bool or frame.face.eyelashes_visible is not True:
        raise ValueError("Invalid speech or lash state")
    a = frame.articulation
    e = frame.face.expression
    closure = frame.face.eyelid_closure
    channels = {
        "blink": closure, "jaw": a.mouth.jaw,
        "lip_roundness": a.mouth.roundness, "lip_spread": a.mouth.spread,
        "lip_seal": a.mouth.seal, "tongue_tip": a.tongue_tip,
        "tongue_back": a.tongue_back, "lip_bite": a.lip_bite,
        "brow_raise": e.brow_raise, "brow_furrow": e.brow_furrow,
        "cheek_raise": e.cheek_raise, "smile": e.smile, "frown": e.frown,
        "expression_jaw": e.jaw_open,
    }
    if any(not math.isfinite(v) or not 0 <= v <= 1 for v in channels.values()):
        raise ValueError("Face channel outside normalized range")
    if not math.isfinite(e.head_tilt) or not -15 <= e.head_tilt <= 15:
        raise ValueError("Invalid head tilt")
    # These are provisional fractions of total lid travel, not mesh offsets.
    lids = {"upper_travel": closure*.85, "lower_travel": closure*.15}
    return {"version": 1, "type": "semantic_face", "session": frame.session,
            "sequence": sequence, "position_seconds": frame.position,
            "speaking": frame.speaking, "channels": channels,
            "lids": {"left": dict(lids), "right": dict(lids)},
            "eyelashes": {"visible": True, "attachment": "upper_lid"},
            "head_tilt_degrees": e.head_tilt}
