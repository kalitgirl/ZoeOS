"""Bounded jaw-opening envelope derived from the final PCM speech artifact.

This is amplitude-driven articulation, not phoneme recognition or forced alignment.
No text, voice identity, or face geometry is inferred.
"""
from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

STEP = 0.02
MAX_SECONDS = 120
MAX_FRAMES = MAX_SECONDS * 50


def jaw_envelope(path: Path) -> dict:
    with wave.open(str(path), "rb") as wav:
        rate, channels, width, frames = (wav.getframerate(), wav.getnchannels(),
                                         wav.getsampwidth(), wav.getnframes())
        if not (8000 <= rate <= 96000 and 1 <= channels <= 2 and width == 2
                and 0 < frames <= rate * MAX_SECONDS):
            raise ValueError("unsupported_jaw_audio")
        hop = max(1, round(rate * STEP))
        rms = []
        for offset in range(0, frames, hop):
            count = min(hop, frames - offset)
            raw = wav.readframes(count)
            if len(raw) != count * channels * width:
                raise ValueError("truncated_jaw_audio")
            squares = sum(sample * sample for (sample,) in struct.iter_unpack("<h", raw))
            rms.append(math.sqrt(squares / (count * channels)) / 32768)
        if len(rms) > MAX_FRAMES:
            raise ValueError("jaw_audio_too_long")
    # Absolute silence gate prevents amplification of tiny background noise.
    # Use a robust upper percentile rather than a single transient peak.
    sorted_rms = sorted(rms)
    upper = sorted_rms[int(0.9 * (len(rms) - 1))]
    lower = sorted_rms[int(0.1 * (len(rms) - 1))]
    # A converter can replace speech pauses with sustained noise or a nearly
    # constant carrier. Do not manufacture articulation from that signal.
    if len(rms) >= 25 and lower >= 0.03 and upper < lower * 1.3:
        raise ValueError("jaw_audio_insufficient_dynamic_range")
    reference = max(0.04, upper)
    gate = max(0.006, reference * 0.045)
    values = []
    previous = 0.0
    for energy in rms:
        target = min(0.75, max(0.0, (energy - gate) / max(reference - gate, 0.001)) * 0.75)
        # Faster attack than release, but force a closed mouth during silence.
        previous = 0.0 if energy <= gate else previous + (target - previous) * (0.72 if target > previous else 0.42)
        values.append(round(previous, 4))
    return {"schema": "zoeos.jaw-envelope.v1", "source": "final_pcm_rms",
            "phoneme_alignment": False, "step_seconds": hop / rate,
            "duration_seconds": frames / rate, "values": values}
