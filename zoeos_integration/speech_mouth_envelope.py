"""Bounded PCM mouth-opening cues; not phonemes or a renderer activation."""
from array import array
import math
import sys
import wave

FRAME_MS = 40
MAX_SECONDS = 60


def build_envelope(path):
    """Extract 0..1 RMS-derived opening levels from a trusted PCM16 WAV."""
    with wave.open(str(path), 'rb') as wav:
        rate, channels, frames = wav.getframerate(), wav.getnchannels(), wav.getnframes()
        if (wav.getsampwidth() != 2 or channels not in (1, 2)
                or not 8000 <= rate <= 48000 or not 0 < frames <= rate * MAX_SECONDS
                or wav.getcomptype() != 'NONE'):
            raise ValueError('unsupported_mouth_audio')
        levels = []
        # Exact rational frame boundaries avoid drift at non-divisible sample rates.
        offset = 0
        while offset < frames:
            end = min(frames, (len(levels) + 1) * FRAME_MS * rate // 1000)
            raw = wav.readframes(end - offset)
            if len(raw) != (end - offset) * channels * 2:
                raise ValueError('truncated_mouth_audio')
            samples = array('h', raw)
            if sys.byteorder != 'little':
                samples.byteswap()
            rms = math.sqrt(sum(value * value for value in samples) / len(samples)) / 32768
            # Fixed noise floor and compression; no per-clip peak normalisation.
            opening = min(1.0, max(0.0, (rms - 0.015) / 0.185))
            levels.append(round(opening, 4))
            offset = end
        return {'version': 1, 'kind': 'rms_mouth_open', 'frame_ms': FRAME_MS,
                'duration_ms': round(frames * 1000 / rate, 3), 'levels': levels}


def optional_envelope(runner, artifact_id):
    """Resolve only through the existing voice-artifact registry; fail independently."""
    try:
        path = runner.artifact_path(artifact_id)
        return build_envelope(path) if path is not None else None
    except (OSError, ValueError, wave.Error, EOFError):
        return None
