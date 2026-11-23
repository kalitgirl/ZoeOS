"""Opt-in Montreal Forced Aligner adapter for final converted speech.

Requires a separately installed MFA binary, pronunciation dictionary and acoustic
model. No downloads, synthetic phoneme timestamps or Live2D activation.
MFA TextGrid contains no per-phone confidence: retain None, never invent 1.0.
"""
from __future__ import annotations

import hashlib
import math
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

from .phoneme_contract import SCHEMA, _phoneme, validate_final_audio_alignment

_ITEM = re.compile(r'^\s*item \[\d+\]:\s*$')
_INTERVAL = re.compile(r'^\s*intervals \[\d+\]:\s*$')
_NAME = re.compile(r'^\s*name\s*=\s*"((?:[^"]|"")*)"\s*$')
_CLASS = re.compile(r'^\s*class\s*=\s*"([^"]+)"\s*$')
_TEXT = re.compile(r'^\s*text\s*=\s*"((?:[^"]|"")*)"\s*$')
_TIME = re.compile(r'^\s*(xmin|xmax)\s*=\s*(\S+)\s*$')
_VERSION = re.compile(r'\b(\d+\.\d+(?:\.\d+)?)\b')
_SILENCE = frozenset({'SIL', 'SP', 'SILENCE'})
_UNKNOWN = frozenset({'', 'SPN', '<UNK>'})


def parse_mfa_textgrid(contents: str) -> list[dict]:
    """Read the long-form Praat TextGrid 'phones' interval tier only."""
    if not isinstance(contents, str) or len(contents) > 2_000_000 or '"TextGrid"' not in contents[:400]:
        raise ValueError('invalid_mfa_textgrid')
    tier = None
    tier_class = None
    found = False
    current = None
    segments = []

    def flush():
        nonlocal current
        if current is None or tier != 'phones':
            current = None
            return
        if tier_class != 'IntervalTier' or set(current) != {'xmin', 'xmax', 'text'}:
            raise ValueError('invalid_mfa_phone_interval')
        try:
            start = float(current['xmin'])
            end = float(current['xmax'])
        except (ValueError, TypeError) as exc:
            raise ValueError('invalid_mfa_phone_interval') from exc
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
            raise ValueError('invalid_mfa_phone_interval')
        phone = current['text'].replace('""', '"').strip().upper()
        if phone not in _UNKNOWN:
            phone = 'SIL' if phone in _SILENCE else phone
            if not _phoneme(phone):
                raise ValueError('unsupported_mfa_phoneme_inventory')
            segments.append({'phoneme': phone, 'start_seconds': start,
                             'end_seconds': end, 'confidence': None})
            if len(segments) > 12000:
                raise ValueError('mfa_alignment_too_many_segments')
        current = None

    for line in contents.splitlines():
        if _ITEM.fullmatch(line):
            flush()
            tier = None
            tier_class = None
        elif match := _NAME.fullmatch(line):
            if current is None:
                tier = match.group(1).replace('""', '"').strip().lower()
                if tier == 'phones':
                    if found:
                        raise ValueError('duplicate_mfa_phone_tier')
                    found = True
        elif match := _CLASS.fullmatch(line):
            if current is None:
                tier_class = match.group(1)
        elif _INTERVAL.fullmatch(line):
            flush()
            if tier == 'phones':
                current = {}
        elif current is not None and (match := _TIME.fullmatch(line)):
            if match.group(1) in current:
                raise ValueError('invalid_mfa_phone_interval')
            current[match.group(1)] = match.group(2)
        elif current is not None and (match := _TEXT.fullmatch(line)):
            if 'text' in current:
                raise ValueError('invalid_mfa_phone_interval')
            current['text'] = match.group(1)
    flush()
    if not found or not segments:
        raise ValueError('mfa_phone_tier_missing_or_empty')
    if not any(segment['phoneme'] != 'SIL' for segment in segments):
        raise ValueError('mfa_no_speech_phonemes')
    return segments


def run_mfa_alignment(final_wav: Path, transcript: str, *, dictionary: Path,
                      acoustic_model: Path, executable: str = 'mfa',
                      timeout_seconds: int = 300) -> dict:
    """Invoke MFA on a private final-WAV snapshot and validate its output.

    Only trusted local operators should configure the executable and models.
    This is not a production API endpoint or proof of alignment accuracy.
    """
    if not isinstance(transcript, str) or not transcript.strip() or len(transcript) > 4000 or '\n' in transcript or '\r' in transcript or '\x00' in transcript:
        raise ValueError('invalid_mfa_transcript')
    if type(timeout_seconds) is not int or not 10 <= timeout_seconds <= 900:
        raise ValueError('invalid_mfa_timeout')
    if not isinstance(executable, str) or not executable.strip():
        raise ValueError('invalid_mfa_executable')
    resolved = shutil.which(executable)
    if resolved is None:
        raise RuntimeError('mfa_engine_not_installed')
    dictionary, acoustic_model = Path(dictionary), Path(acoustic_model)
    if not dictionary.is_file() or not (acoustic_model.is_file() or acoustic_model.is_dir()):
        raise RuntimeError('mfa_models_not_configured')
    final_wav = Path(final_wav)
    if final_wav.stat().st_size > 60_000_000:
        raise ValueError('mfa_final_audio_too_large')
    with wave.open(str(final_wav), 'rb') as wav:
        if wav.getcomptype() != 'NONE' or wav.getsampwidth() != 2 or wav.getnchannels() not in (1, 2) or not 8000 <= wav.getframerate() <= 96000 or not 0 < wav.getnframes() <= wav.getframerate() * 120:
            raise ValueError('unsupported_mfa_final_audio')
    digest = hashlib.sha256(final_wav.read_bytes()).hexdigest()
    try:
        version_result = subprocess.run([resolved, '--version'], capture_output=True,
                                        text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError('mfa_version_unavailable') from exc
    version_match = _VERSION.search(version_result.stdout + ' ' + version_result.stderr)
    if version_result.returncode != 0 or not version_match:
        raise RuntimeError('mfa_version_unavailable')
    with tempfile.TemporaryDirectory(prefix='zoe-mfa-') as temp:
        work = Path(temp)
        corpus, output = work / 'corpus', work / 'output'
        corpus.mkdir()
        output.mkdir()
        staged = corpus / 'utterance.wav'
        shutil.copyfile(final_wav, staged)
        if hashlib.sha256(staged.read_bytes()).hexdigest() != digest:
            raise ValueError('mfa_final_audio_changed')
        (corpus / 'utterance.lab').write_text(transcript, encoding='utf-8')
        command = [resolved, 'align', str(corpus), str(dictionary.resolve()),
                   str(acoustic_model.resolve()), str(output), '--clean']
        try:
            result = subprocess.run(command, capture_output=True, text=True,
                                    timeout=timeout_seconds, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError('mfa_alignment_unavailable') from exc
        if result.returncode != 0:
            raise RuntimeError('mfa_alignment_failed')
        if hashlib.sha256(staged.read_bytes()).hexdigest() != digest:
            raise ValueError('mfa_staged_audio_changed')
        if (corpus / 'utterance.lab').read_text(encoding='utf-8') != transcript:
            raise ValueError('mfa_staged_transcript_changed')
        textgrid = output / 'utterance.TextGrid'
        if not textgrid.is_file() or textgrid.is_symlink() or textgrid.stat().st_size > 2_000_000:
            raise RuntimeError('mfa_textgrid_missing')
        intervals = parse_mfa_textgrid(textgrid.read_text(encoding='utf-8'))
        if hashlib.sha256(final_wav.read_bytes()).hexdigest() != digest:
            raise ValueError('mfa_final_audio_changed')
    payload = {
        'schema': SCHEMA,
        'audio_sha256': digest,
        'transcript_sha256': hashlib.sha256(transcript.encode('utf-8')).hexdigest(),
        'source': 'external_forced_aligner',
        'engine': {'name': 'Montreal Forced Aligner', 'version': version_match.group(1)},
        'segments': intervals,
    }
    return validate_final_audio_alignment(payload, final_wav, transcript)
