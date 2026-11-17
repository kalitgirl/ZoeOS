"""Conservative pause/dynamics restoration for aligned, synthetic-source TTS conversion.

Applies attenuation only. It does not reconstruct consonants, phonemes or speaker
identity, and it must never be described as phoneme alignment or voice quality.
"""
from __future__ import annotations

from array import array
import math
import os
from pathlib import Path
import sys
import tempfile
import wave

MAX_SECONDS = 120
STEP = 0.02
METHOD = "source_envelope_attenuation_v1"


def _read(path: Path):
    with wave.open(str(path), "rb") as wav:
        rate, channels, width, frames = (wav.getframerate(), wav.getnchannels(),
                                         wav.getsampwidth(), wav.getnframes())
        if not (8000 <= rate <= 96000 and 1 <= channels <= 2 and width == 2
                and 0 < frames <= rate * MAX_SECONDS):
            raise ValueError("unsupported_dynamics_audio")
        raw = wav.readframes(frames)
        if len(raw) != frames * channels * 2:
            raise ValueError("truncated_dynamics_audio")
    samples = array("h")
    samples.frombytes(raw)
    if sys.byteorder != "little":
        samples.byteswap()
    return rate, channels, samples


def _energies(rate, channels, samples, hop):
    values = []
    frame_count = len(samples) // channels
    for start in range(0, frame_count, hop):
        end = min(frame_count, start + hop)
        a, b = start * channels, end * channels
        power = sum(float(v) * v for v in samples[a:b]) / (b - a)
        values.append(math.sqrt(power) / 32768.0)
    return values


def _percentile(values, fraction):
    ordered = sorted(values)
    return ordered[int(fraction * (len(ordered) - 1))]


def restore_source_dynamics(source: Path, converted: Path) -> dict:
    """Attenuate flat converted PCM using source amplitude, only if time-aligned.

    A non-applied result never changes the converted file. A successful result
    is atomically replaced before its artifact checksum and provenance are made.
    """
    try:
        sr, sc, source_samples = _read(Path(source))
        cr, cc, converted_samples = _read(Path(converted))
    except (OSError, EOFError, wave.Error, ValueError):
        return {"status": "unsupported_audio", "method": None}
    source_seconds = len(source_samples) / (sr * sc)
    converted_seconds = len(converted_samples) / (cr * cc)
    if abs(source_seconds - converted_seconds) > min(0.12, max(0.05, converted_seconds * .003)):
        return {"status": "timing_mismatch", "method": None}
    sh, ch = max(1, round(sr * STEP)), max(1, round(cr * STEP))
    source_rms = _energies(sr, sc, source_samples, sh)
    converted_rms = _energies(cr, cc, converted_samples, ch)
    source_upper = _percentile(source_rms, .9)
    source_lower = _percentile(source_rms, .1)
    converted_upper = _percentile(converted_rms, .9)
    converted_lower = _percentile(converted_rms, .1)
    if source_upper < .02 or source_lower > source_upper * .35:
        return {"status": "source_insufficient_dynamics", "method": None}
    if converted_lower < .03 or converted_upper >= converted_lower * 1.3:
        return {"status": "converted_already_dynamic", "method": None}
    gate = max(.006, source_upper * .06)
    if source_upper <= gate:
        return {"status": "source_insufficient_dynamics", "method": None}
    gains = []
    for i in range(len(converted_rms)):
        # Index by time rather than sample index: source and output rates differ.
        source_index = min(len(source_rms) - 1, int((i * ch / cr) / (sh / sr)))
        energy = source_rms[source_index]
        gains.append(min(1.0, max(0.0, (energy - gate) / (source_upper - gate))))
    if not any(g > .3 for g in gains) or not any(g == 0 for g in gains):
        return {"status": "source_insufficient_dynamics", "method": None}
    processed = array("h")
    fade = max(1, round(cr * .005))
    prior = gains[0]
    for i, gain in enumerate(gains):
        start = i * ch
        stop = min(len(converted_samples) // cc, (i + 1) * ch)
        for frame in range(start, stop):
            # Five-millisecond ramp at transitions avoids sample discontinuity.
            g = prior + (gain - prior) * min(1.0, (frame - start) / fade)
            for channel in range(cc):
                processed.append(int(round(converted_samples[frame * cc + channel] * g)))
        prior = gain
    if len(processed) != len(converted_samples):
        raise ValueError("dynamics_frame_mismatch")
    target = Path(converted)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix="dynamics-", suffix=".wav", delete=False) as tmp:
            temp_path = Path(tmp.name)
        with wave.open(str(temp_path), "wb") as out:
            out.setparams((cc, 2, cr, 0, "NONE", "not compressed"))
            if sys.byteorder != "little":
                processed.byteswap()
            out.writeframes(processed.tobytes())
        os.replace(temp_path, target)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    return {"status": "applied", "method": METHOD}
