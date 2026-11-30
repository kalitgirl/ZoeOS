"""Independent offline ASR smoke test; no VoxLock weights or live activation."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import wave

RATE = 16000
MAX_WAV = 30 * RATE * 2 + 65536


def smoke(audio, command, identity, recognize, *, reference_text=None):
    """Run one checked WAV snapshot; recognize uses the RC57 worker contract."""
    with Path(audio).open('rb') as f:
        raw = f.read(MAX_WAV + 1)
    if len(raw) > MAX_WAV:
        raise ValueError('wav_too_large')
    with wave.open(io.BytesIO(raw), 'rb') as w:
        frames = w.getnframes()
        if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, RATE) or not RATE <= frames <= 30 * RATE:
            raise ValueError('invalid_pcm_format')
        pcm = w.readframes(frames)
    if len(pcm) != frames * 2:
        raise ValueError('truncated_pcm')
    reference = None
    if reference_text is not None:
        from .voxlock_asr_benchmark import _tokens, _distance
        reference = _tokens(reference_text)
        if not reference or not any(pcm):
            raise ValueError('nonempty_speech_reference_required')
    with tempfile.TemporaryDirectory(prefix='zoe-asr-smoke-') as temp:
        snapshot = Path(temp) / 'audio.wav'
        snapshot.write_bytes(raw)
        words, perf = recognize(command, identity, snapshot, measured=True)
    duration = frames / RATE
    report = {'state': 'asr_smoke_completed', 'model': identity,
            'audio_sha256': hashlib.sha256(raw).hexdigest(), 'audio_seconds': duration,
            'input_silent': not any(pcm), 'recognized_words': len(words),
            'performance': perf, 'wall_real_time_factor': perf['wall_seconds'] / duration,
            'decode_real_time_factor': perf['decode_seconds'] / duration,
            'quality_measured': False, 'isolation_evaluated': False,
            'production_ready': False, 'runtime_readiness_changed': False}
    if reference is not None:
        errors = _distance(reference, words)
        report['reference_score'] = {'reference_words': len(reference), 'word_errors': errors,
                                     'word_error_rate': errors / len(reference)}
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='backend', required=True)
    native = sub.add_parser('native')
    native.add_argument('audio')
    native.add_argument('--reference-text')
    for key in ('checkpoint', 'checkpoint-sha256', 'whisper-version'):
        native.add_argument('--' + key, required=True)
    onnx = sub.add_parser('onnx')
    onnx.add_argument('audio')
    onnx.add_argument('--reference-text')
    for key in ('directory', 'manifest', 'manifest-sha256'):
        onnx.add_argument('--' + key, required=True)
    a = parser.parse_args(argv)
    try:
        from .voxlock_asr_benchmark import _asr
        if a.backend == 'native':
            from .voxlock_whisper_worker import model_id
            identity = model_id(a.checkpoint_sha256, a.whisper_version)
            command = [sys.executable, '-m', 'modules.ZoeVoiceGen.voxlock_whisper_worker',
                       '--checkpoint', a.checkpoint, '--checkpoint-sha256', a.checkpoint_sha256,
                       '--whisper-version', a.whisper_version]
        else:
            from .voxlock_onnx_whisper_worker import model_id
            identity = model_id(a.manifest_sha256)
            command = [sys.executable, '-m', 'modules.ZoeVoiceGen.voxlock_onnx_whisper_worker',
                       '--directory', a.directory, '--manifest', a.manifest,
                       '--manifest-sha256', a.manifest_sha256]
        report = smoke(a.audio, command, identity, _asr, reference_text=a.reference_text)
        print(json.dumps(report, allow_nan=False))
        return 0
    except Exception:
        print(json.dumps({'state': 'asr_smoke_blocked_or_failed', 'backend': a.backend,
                          'production_ready': False, 'runtime_readiness_changed': False}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
