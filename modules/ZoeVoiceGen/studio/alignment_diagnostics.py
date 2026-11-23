"""Conservative diagnostics for final-audio phoneme alignment.

Reports coverage, not alignment accuracy. Never authorises Live2D activation.
"""
from __future__ import annotations

import math


def alignment_diagnostics(alignment: dict) -> dict:
    duration = alignment["duration_seconds"]
    segments = alignment["segments"]
    if type(duration) not in (float, int) or not math.isfinite(duration) or duration <= 0:
        raise ValueError("invalid_alignment_duration")
    voiced = 0.0
    silence = 0.0
    previous_end = 0.0
    gaps = 0.0
    phones = 0
    for segment in segments:
        start, end = segment["start_seconds"], segment["end_seconds"]
        if (type(start) not in (float, int) or type(end) not in (float, int)
                or not math.isfinite(start) or not math.isfinite(end)
                or not (0 <= previous_end <= start < end <= duration + 1e-6)):
            raise ValueError("invalid_alignment_intervals")
        gaps += start - previous_end
        if segment["phoneme"] == "SIL":
            silence += end - start
        else:
            voiced += end - start
            phones += 1
        previous_end = end
    gaps += max(0.0, duration - previous_end)
    coverage = (voiced + silence) / duration
    return {
        "schema": "zoeos.alignment-diagnostics.v1",
        "duration_seconds": duration,
        "speech_phoneme_count": phones,
        "speech_fraction": round(voiced / duration, 6),
        "silence_fraction": round(silence / duration, 6),
        "unlabelled_fraction": round(gaps / duration, 6),
        "labelled_fraction": round(min(1.0, coverage), 6),
        "confidence_available": bool(segments) and all(s["confidence"] is not None for s in segments),
        "timing_accuracy_verified": False,
        "human_review_required": True,
        "rig_activation_allowed": False,
    }
