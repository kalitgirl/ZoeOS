"""Renderer-neutral facial cues for Zoe's existing Live2D face rig.

This module emits parameters only. It never edits textures or replaces rig assets.
"""
from dataclasses import dataclass

EXPRESSIONS = {
    "neutral": (0.0, 0.0, 0.0, 0.0),
    "happy": (0.75, 0.25, 0.0, 0.15),
    "curious": (0.25, 0.65, 0.0, 0.1),
    "concerned": (0.0, -0.25, 0.65, 0.1),
    "sad": (0.0, -0.45, 0.75, 0.0),
    "thinking": (0.1, 0.2, 0.0, 0.0),
    "calm": (0.2, 0.0, 0.0, 0.0),
}
# A/I/E/O/U plus closed-mouth consonants and silence.
VISEME = {"A": "A", "I": "I", "E": "E", "O": "O", "U": "U",
          "M": "closed", "B": "closed", "P": "closed", "sil": "closed"}


@dataclass(frozen=True)
class FacialCue:
    expression: str
    eye_openness: float
    brow_raise: float
    brow_furrow: float
    smile: float
    viseme: str = "closed"
    preserve_eyelashes: bool = True
    preserve_eye_art: bool = True


def expression_cue(name, *, intensity=0.5, viseme="sil"):
    if name not in EXPRESSIONS:
        raise ValueError("unsupported_expression")
    if viseme not in VISEME:
        raise ValueError("unsupported_viseme")
    if not isinstance(intensity, (int, float)) or isinstance(intensity, bool):
        raise ValueError("invalid_intensity")
    amount = max(0.0, min(1.0, float(intensity)))
    smile, raise_brow, furrow, _ = EXPRESSIONS[name]
    return FacialCue(name, 1.0, raise_brow * amount, furrow * amount,
                     smile * amount, VISEME[viseme])


def blink_cue(*, closed=False):
    """Change lid openness only; keep eye artwork and eyelashes intact."""
    return {"eye_openness": 0.0 if closed else 1.0,
            "preserve_eyelashes": True, "preserve_eye_art": True}
