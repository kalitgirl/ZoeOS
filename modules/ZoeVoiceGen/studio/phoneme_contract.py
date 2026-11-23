"""Strict contract for *externally produced* final-audio phoneme timings.

This module does not recognise phonemes, infer timings or modify the avatar.
An upstream forced aligner must provide the timings and its own provenance.
"""
from __future__ import annotations

import hashlib
import math
import re
import wave
from pathlib import Path

SCHEMA = "zoeos.final-audio-phonemes.v1"
VOWELS = frozenset("AA AE AH AO AW AY EH ER EY IH IY OW OY UH UW".split())
CONSONANTS = frozenset("B CH D DH F G HH JH K L M N NG P R S SH T TH V W Y Z ZH".split())
SHA256 = re.compile(r"[a-f0-9]{64}\Z")
MAX_SECONDS = 120.0
MAX_SEGMENTS = 12000


def _phoneme(value: object) -> bool:
    if not isinstance(value, str):
        return False
    if value == "SIL":
        return True
    base = value.rstrip("012")
    suffix = value[len(base):]
    return (base in VOWELS and suffix in ("", "0", "1", "2")) or (base in CONSONANTS and not suffix)


def validate_final_audio_alignment(payload: dict, final_wav: Path, transcript: str) -> dict:
    """Return safe metadata only when the alignment binds to the exact final PCM WAV.

    Checks shape, time bounds and digest, not linguistic accuracy. Caller must
    separately establish that a real forced aligner ran on the final recording.
    """
    if not isinstance(payload, dict) or set(payload) != {
        "schema", "audio_sha256", "transcript_sha256", "source", "engine", "segments"
    } or payload["schema"] != SCHEMA or payload["source"] != "external_forced_aligner":
        raise ValueError("invalid_phoneme_alignment_schema")
    if not all(isinstance(payload[k], str) and SHA256.fullmatch(payload[k])
               for k in ("audio_sha256", "transcript_sha256")):
        raise ValueError("invalid_phoneme_alignment_digest")
    if not isinstance(transcript, str) or not transcript.strip() or len(transcript) > 4000:
        raise ValueError("invalid_phoneme_alignment_transcript")
    if hashlib.sha256(transcript.encode("utf-8")).hexdigest() != payload["transcript_sha256"]:
        raise ValueError("phoneme_alignment_transcript_mismatch")
    engine = payload["engine"]
    if not isinstance(engine, dict) or set(engine) != {"name", "version"} or not all(
        isinstance(engine[k], str) and 0 < len(engine[k]) <= 80 and engine[k].isascii()
        and engine[k].isprintable() for k in ("name", "version")
    ):
        raise ValueError("invalid_phoneme_alignment_engine")
    with wave.open(str(final_wav), "rb") as wav:
        if wav.getcomptype() != "NONE" or wav.getsampwidth() != 2 or not (8000 <= wav.getframerate() <= 96000) or wav.getnchannels() not in (1, 2):
            raise ValueError("unsupported_phoneme_alignment_audio")
        duration = wav.getnframes() / wav.getframerate()
    if not 0 < duration <= MAX_SECONDS:
        raise ValueError("unsupported_phoneme_alignment_audio")
    digest = hashlib.sha256()
    with Path(final_wav).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != payload["audio_sha256"]:
        raise ValueError("phoneme_alignment_audio_mismatch")
    segments = payload["segments"]
    if not isinstance(segments, list) or not 1 <= len(segments) <= MAX_SEGMENTS:
        raise ValueError("invalid_phoneme_alignment_segments")
    previous_end = 0.0
    safe = []
    for segment in segments:
        if not isinstance(segment, dict) or set(segment) != {"phoneme", "start_seconds", "end_seconds", "confidence"}:
            raise ValueError("invalid_phoneme_alignment_segment")
        phoneme = segment["phoneme"]
        start, end, confidence = (segment[k] for k in ("start_seconds", "end_seconds", "confidence"))
        # MFA's TextGrid has no per-phoneme confidence. None means unknown,
        # never manufacture a perfect confidence value from a successful run.
        confidence_valid = (confidence is None or
                            (type(confidence) in (float, int) and
                             math.isfinite(confidence) and 0 <= confidence <= 1))
        if not _phoneme(phoneme) or not all(type(v) in (float, int) and math.isfinite(v)
                                        for v in (start, end)) or not confidence_valid or not (
            0 <= previous_end <= start < end <= duration + 1e-6
        ):
            raise ValueError("invalid_phoneme_alignment_segment")
        safe.append({"phoneme": phoneme, "start_seconds": float(start),
                     "end_seconds": min(float(end), duration),
                     "confidence": None if confidence is None else float(confidence)})
        previous_end = end
    return {"schema": SCHEMA, "audio_sha256": payload["audio_sha256"],
            "source": "external_forced_aligner", "engine": dict(engine),
            "transcript_sha256": payload["transcript_sha256"],
            "duration_seconds": duration, "phoneme_alignment": True,
            "accuracy_human_reviewed": False, "segments": safe}


def active_phoneme(alignment: dict, seconds: float) -> str | None:
    """Return only an explicitly supplied interval; gaps remain unlabelled."""
    if type(seconds) not in (float, int) or not math.isfinite(seconds) or seconds < 0:
        return None
    for segment in alignment["segments"]:
        if segment["start_seconds"] <= seconds < segment["end_seconds"]:
            return segment["phoneme"]
        if segment["start_seconds"] > seconds:
            break
    return None
