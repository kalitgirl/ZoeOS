"""Speech-to-face *intent* planning for validated final-audio phonemes.

No inference, mouth artwork, Live2D parameter activation or jaw geometry here.
The 14 labels are semantic targets, NOT 14 verified/painted Zoe mouth shapes.
A separately qualified facial rig must implement the actual deformation.
"""
from __future__ import annotations

import math
from pathlib import Path

from .phoneme_contract import (CONSONANTS, VOWELS,
                               validate_final_audio_alignment)

SCHEMA = "zoeos.mouth-intent.v1"
# Distinct, mutually exclusive semantic classes; not Live2D parameter IDs.
INTENTS = frozenset({
    "rest", "bilabial", "labiodental", "dental", "alveolar",
    "sibilant", "postalveolar", "velar", "rhotic", "rounded",
    "spread", "open", "breath", "palatal",
})
GROUPS = {
    "rest": "SIL",
    "bilabial": "B P M",
    "labiodental": "F V",
    "dental": "TH DH",
    "alveolar": "T D N L",
    "sibilant": "S Z",
    "postalveolar": "SH ZH CH JH",
    "velar": "K G NG",
    "rhotic": "R ER",
    "rounded": "W UW OW OY AO UH",
    "spread": "IY IH EY EH",
    "open": "AA AE AH AW AY",
    "breath": "HH",
    "palatal": "Y",
}
PHONEME_TO_INTENT = {}
for _intent, _phonemes in GROUPS.items():
    for _phoneme in _phonemes.split():
        if _phoneme in PHONEME_TO_INTENT:
            raise RuntimeError("duplicate_mouth_intent_phoneme")
        PHONEME_TO_INTENT[_phoneme] = _intent
if set(PHONEME_TO_INTENT) != VOWELS | CONSONANTS | {"SIL"}:
    raise RuntimeError("incomplete_mouth_intent_phoneme_mapping")


def _intent(phoneme: str) -> str:
    # ARPAbet stress 0/1/2 modifies vowels only; validated upstream.
    return PHONEME_TO_INTENT[phoneme.rstrip("012")]


def build_mouth_intents(payload: dict, final_wav: Path, transcript: str,
                        *, minimum_confidence: float = 0.65) -> dict:
    """Produce a fail-closed semantic timeline from the *exact* final WAV.

    This does not prove an external aligner really ran; engine metadata is
    self-reported, so the timeline is never marked as production-rig ready.
    """
    if (type(minimum_confidence) not in (float, int)
            or not math.isfinite(minimum_confidence)
            or not 0 <= minimum_confidence <= 1):
        raise ValueError("invalid_mouth_intent_confidence_threshold")
    alignment = validate_final_audio_alignment(payload, final_wav, transcript)
    segments = []
    for segment in alignment["segments"]:
        phoneme = segment["phoneme"]
        # Unknown confidence is not equivalent to 1.0 or 0.0. Until a
        # qualified confidence source or human review exists, fail closed.
        trusted = (segment["confidence"] is not None and
                   segment["confidence"] >= minimum_confidence)
        intent = _intent(phoneme) if trusted else "rest"
        # A lower jaw may move only vertically; do not imply a head/neck transform.
        jaw_constraint = "closed" if intent in ("rest", "bilabial") else "audio_driven"
        segments.append({
            "start_seconds": segment["start_seconds"],
            "end_seconds": segment["end_seconds"],
            "phoneme": phoneme if trusted else None,
            "intent": intent,
            "jaw_constraint": jaw_constraint,
            "confidence_accepted": trusted,
        })
    return {
        "schema": SCHEMA,
        "audio_sha256": alignment["audio_sha256"],
        "transcript_sha256": alignment["transcript_sha256"],
        "duration_seconds": alignment["duration_seconds"],
        "source": "validated_alignment_metadata",
        "aligner_execution_verified": False,
        "rig_activation_allowed": False,
        "mouth_shapes_painted": False,
        "minimum_confidence": float(minimum_confidence),
        "segments": segments,
    }


def sample_mouth_intent(timeline: dict, seconds: float) -> dict:
    """Sample a timeline at actual media time; pauses/gaps close the mouth."""
    neutral = {"intent": "rest", "jaw_constraint": "closed", "phoneme": None}
    if (type(seconds) not in (float, int) or not math.isfinite(seconds)
            or seconds < 0 or seconds >= timeline["duration_seconds"]):
        return neutral
    for segment in timeline["segments"]:
        if segment["start_seconds"] <= seconds < segment["end_seconds"]:
            return {key: segment[key] for key in neutral}
        if segment["start_seconds"] > seconds:
            break
    return neutral
