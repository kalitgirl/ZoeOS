"""Opt-in local ZoeVoiceGen CLI bridge for target-speaker transcription."""
import io
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import threading
import wave
from . import zoespeech_speaker

RATE = 16000
MAX_PCM = 60 * RATE * 2
MAX_METADATA = 65536
_LOCK = threading.Lock()


def _settings():
    parts = shlex.split(os.environ.get('ZOEOS_SPEECH_ISOLATION_COMMAND', ''))
    executable = shutil.which(parts[0]) if parts else None
    reference = os.environ.get('ZOEOS_SPEAKER_REFERENCE', '').strip()
    model = os.environ.get('ZOEOS_SPEECH_ISOLATION_MODEL', '').strip()
    if not executable or not reference or not model or len(model) > 128:
        raise ValueError('isolation_settings_missing')
    path = Path(reference).expanduser().resolve()
    if not path.is_file():
        raise ValueError('isolation_reference_missing')
    return [str(Path(executable).resolve()), *parts[1:]], path, model


def configuration(speaker=None):
    enabled = os.environ.get('ZOEOS_SPEECH_TARGET_ISOLATION', '') == '1'
    ready = False
    if enabled:
        try:
            _settings()
            speaker = zoespeech_speaker.configuration() if speaker is None else speaker
            ready = speaker['enabled'] is True and speaker['configured'] is True
        except (OSError, ValueError):
            pass
    return {'enabled': enabled, 'configured': ready,
            'backend_readiness_verified': False, 'provider': 'local_voicegen_command'}


def _write_wav(path, raw):
    with wave.open(str(path), 'wb') as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(raw)


def _read_output(path, expected_bytes):
    if path.is_symlink() or not path.is_file():
        raise ValueError('isolation_output_missing')
    with path.open('rb') as handle:
        raw = handle.read(MAX_PCM + 65537)
    if len(raw) > MAX_PCM + 65536:
        raise ValueError('isolation_output_too_large')
    with wave.open(io.BytesIO(raw), 'rb') as source:
        if (source.getnchannels() != 1 or source.getsampwidth() != 2 or
                source.getframerate() != RATE or source.getnframes()*2 != expected_bytes):
            raise ValueError('isolation_output_format_mismatch')
        pcm = source.readframes(source.getnframes())
        if len(pcm) != expected_bytes or not any(pcm):
            raise ValueError('isolation_output_invalid')
    return pcm


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_backend_metadata')
        result[key] = value
    return result


def _run(parts, timeout):
    # Host-configured executable, no shell, no HTTP adapter. The trusted child
    # is not sandboxed. Capture bounded metadata for parsing, not raw logs.
    with tempfile.TemporaryFile() as log:
        subprocess.run(parts, stdin=subprocess.DEVNULL, stdout=log,
                       stderr=subprocess.DEVNULL, timeout=timeout, check=True)
        log.seek(0)
        raw = log.read(MAX_METADATA+1)
    if len(raw) > MAX_METADATA:
        raise ValueError('isolation_metadata_too_large')
    result = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(result, dict):
        raise ValueError('isolation_metadata_invalid')
    return result


def isolate(pcm):
    """Process only explicitly enabled local PCM; never fall back on failure."""
    config = configuration()
    if not config['enabled']:
        return pcm
    if not config['configured']:
        raise RuntimeError('target_isolation_not_configured')
    if not isinstance(pcm, bytes) or not 0 < len(pcm) <= MAX_PCM or len(pcm) % 2:
        raise RuntimeError('target_isolation_invalid_audio')
    if not _LOCK.acquire(blocking=False):
        raise RuntimeError('target_isolation_busy')
    try:
        command, reference, model = _settings()
        health = _run(command + ['--health'], 10)
        operation = health.get('operations', {}).get('voice_isolation', {})
        # The bundled v1.3 "target_reference_supported" flag alone is not
        # a claim that real overlapping-speaker extraction is ready.
        if (health.get('ok') is not True or operation.get('ready') is not True
                or operation.get('target_speaker_extraction_ready') is not True
                or operation.get('offline_ready') is not True):
            raise RuntimeError('target_isolation_not_ready')
        enrolled = zoespeech_speaker._reference(reference)
        with tempfile.TemporaryDirectory(prefix='zoespeech-isolation-') as tmp:
            root = Path(tmp)
            source, target, output, request = [root/name for name in
                ('source.wav','reference.wav','output.wav','request.json')]
            _write_wav(source, pcm)
            _write_wav(target, enrolled)
            request.write_text(json.dumps({'schema_version':1, 'operation':'voice_isolation',
                'mode':'target', 'source_audio':str(source), 'target_reference':str(target),
                'sample_rate':RATE, 'cleanup':False, 'keep_intermediates':False}), encoding='utf-8')
            result = _run(command + ['--request', str(request), '--output', str(output)], 45)
            if (result.get('ok') is not True or result.get('operation') != 'voice_isolation'
                    or result.get('model') != model
                    or result.get('target_speaker_extraction') is not True):
                raise ValueError('isolation_result_unverified')
            return _read_output(output, len(pcm))
    except RuntimeError as exc:
        if str(exc) == 'target_isolation_not_ready':
            raise
        raise RuntimeError('target_isolation_failed') from None
    except Exception:
        raise RuntimeError('target_isolation_failed') from None
    finally:
        _LOCK.release()
