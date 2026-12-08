"""Optional local reference-speaker matching for recognition quality, never authentication."""
import importlib.util
import math
import os
from pathlib import Path
import threading
import wave
import hashlib

RATE = 16000
_LOCK = threading.Lock()
_CACHE = None


def configuration():
    enabled = os.environ.get("ZOEOS_SPEAKER_FILTER", "").lower() in {"1", "true", "yes"}
    reference = os.environ.get("ZOEOS_SPEAKER_REFERENCE", "").strip()
    weights = os.environ.get("ZOEOS_SPEAKER_WEIGHTS", "").strip()
    exclusion = os.environ.get("ZOEOS_SPEAKER_EXCLUSION_REFERENCE", "").strip()
    try:
        threshold = float(os.environ.get("ZOEOS_SPEAKER_THRESHOLD", "0.80"))
    except ValueError:
        threshold = math.nan
    try:
        margin = float(os.environ.get("ZOEOS_SPEAKER_EXCLUSION_MARGIN", "0.10"))
    except ValueError:
        margin = math.nan
    ready = enabled and bool(reference and weights) and 0.5 <= threshold <= 1.0
    if ready:
        ready = (Path(reference).expanduser().is_file() and Path(weights).expanduser().is_file()
                 and importlib.util.find_spec("resemblyzer") is not None)
    if ready and exclusion:
        ready = 0.05 <= margin <= 0.5 and Path(exclusion).expanduser().is_file()
    return {"enabled": enabled, "configured": bool(ready), "threshold": threshold if math.isfinite(threshold) else None,
            "provider": "resemblyzer", "authentication": False,
            "exclusion_requested": bool(enabled and exclusion),
            "exclusion_margin": margin if enabled and exclusion and math.isfinite(margin) else None}


def cosine(a, b):
    a, b = list(a), list(b)
    if not a or len(a) != len(b) or not all(math.isfinite(x) for x in a+b):
        raise ValueError("invalid_speaker_embedding")
    denom = math.sqrt(sum(x*x for x in a) * sum(x*x for x in b))
    if not math.isfinite(denom) or denom <= 0:
        raise ValueError("invalid_speaker_embedding")
    return max(-1., min(1., sum(x*y for x, y in zip(a,b)) / denom))


def _reference(path):
    if path.stat().st_size > 1_000_000:
        raise ValueError("invalid_speaker_reference")
    with wave.open(str(path), "rb") as source:
        n = source.getnframes()
        if (source.getframerate() != RATE or source.getnchannels() != 1
                or source.getsampwidth() != 2 or not RATE*5 <= n <= RATE*30):
            raise ValueError("invalid_speaker_reference")
        raw = source.readframes(n)
        if len(raw) != n * 2:
            raise ValueError("invalid_speaker_reference")
    return raw


def match(pcm16):
    """Input is bounded decoded 16 kHz mono PCM; returns nothing on accepted audio."""
    global _CACHE
    config = configuration()
    if not config["enabled"]:
        return
    if not config["configured"]:
        raise RuntimeError("speaker_filter_not_configured")
    if len(pcm16) < RATE * 2 or len(pcm16) % 2:
        raise RuntimeError("speaker_audio_too_short")
    if not _LOCK.acquire(blocking=False):
        raise RuntimeError("speaker_filter_busy")
    try:
        import numpy as np
        from resemblyzer import VoiceEncoder, preprocess_wav
        ref = Path(os.environ["ZOEOS_SPEAKER_REFERENCE"].strip()).expanduser().resolve()
        weights = Path(os.environ["ZOEOS_SPEAKER_WEIGHTS"].strip()).expanduser().resolve()
        raw = _reference(ref)
        excluded = None
        if config["exclusion_requested"]:
            excluded = _reference(Path(os.environ["ZOEOS_SPEAKER_EXCLUSION_REFERENCE"].strip()).expanduser().resolve())
            if excluded == raw:
                raise ValueError("identical_speaker_references")
        st = weights.stat()
        key = (str(weights), st.st_size, st.st_mtime_ns, hashlib.sha256(raw).digest(),
               hashlib.sha256(excluded).digest() if excluded is not None else None)
        def processed(data):
            pcm = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.
            return preprocess_wav(pcm, source_sr=RATE)
        if _CACHE is None or _CACHE[0] != key:
            encoder = VoiceEncoder(device="cpu", verbose=False, weights_fpath=weights)
            def enroll(data):
                speech = processed(data)
                if speech.size < RATE * 3:
                    raise ValueError("reference_has_insufficient_speech")
                embedding = encoder.embed_utterance(speech)
                cosine(embedding, embedding)  # Validate before caching.
                return embedding
            _CACHE = (key, encoder, enroll(raw), enroll(excluded) if excluded is not None else None)
        _, encoder, reference, exclusion = _CACHE
        candidate = processed(pcm16)
        if candidate.size < RATE:
            raise RuntimeError("speaker_audio_too_short")
        embedding = encoder.embed_utterance(candidate)
        score = cosine(reference, embedding)
        excluded_score = cosine(exclusion, embedding) if exclusion is not None else None
    except RuntimeError as exc:
        if str(exc) == "speaker_audio_too_short":
            raise
        raise RuntimeError("speaker_filter_failed") from None
    except Exception:
        raise RuntimeError("speaker_filter_failed") from None
    finally:
        _LOCK.release()
    if score < config["threshold"] or (excluded_score is not None and
            score - excluded_score < config["exclusion_margin"]):
        raise RuntimeError("speaker_not_matched")
