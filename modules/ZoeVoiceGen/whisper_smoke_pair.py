"""Run RC58 on the two pinned RC69 WAVs; never install or download models."""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

CASES = {
    'speech.wav': ('607c36ffa7d143cabeb6fda8aec8b37b2a7eaada0069da5d0a7ec84751f6b02b', 59929, False),
    'silence.wav': ('20eaebffe1816e0ffa6f7f854f5ef4ea80d5349faaf0ce1fec1b713e7fde58fa', 32000, True),
}
MAX_REPORT = 65536
SPEECH_REFERENCE = "Hello Zoe. This is a speech recognition test."
REFERENCE_WORDS = 8


def verified_inputs(root):
    result = {}
    for name, (digest, frames, silent) in CASES.items():
        with (Path(root) / name).open('rb') as f:
            raw = f.read(200001)
        if len(raw) > 200000 or hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('fixture_digest_mismatch:' + name)
        with wave.open(io.BytesIO(raw), 'rb') as wav:
            pcm = wav.readframes(frames)
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()) != (1, 2, 16000, frames):
                raise ValueError('fixture_format_mismatch:' + name)
            if len(pcm) != frames * 2 or (not any(pcm)) != silent:
                raise ValueError('fixture_pcm_mismatch:' + name)
        result[name] = raw
    return result


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_report_key')
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError('nonfinite_report_value')


def _number(value):
    return type(value) in (int, float) and 0 <= value <= 1e12 and math.isfinite(value)


def validate_report(raw, identity, name, *, require_reference=False):
    """Validate the entire RC58 metrics-only response, including numeric consistency."""
    if len(raw) > MAX_REPORT:
        raise ValueError('report_too_large')
    row = json.loads(raw, object_pairs_hook=_unique, parse_constant=_reject_constant)
    digest, frames, silent = CASES[name]
    expected = {'state', 'model', 'audio_sha256', 'audio_seconds', 'input_silent',
                'recognized_words', 'performance', 'wall_real_time_factor', 'decode_real_time_factor',
                'quality_measured', 'isolation_evaluated', 'production_ready', 'runtime_readiness_changed'}
    if require_reference:
        if silent:
            raise ValueError('silence_has_no_word_error_rate')
        expected.add('reference_score')
    if (not isinstance(row, dict) or set(row) != expected
            or row['state'] != 'asr_smoke_completed' or row['model'] != identity
            or row['audio_sha256'] != digest or row['audio_seconds'] != frames / 16000
            or row['input_silent'] is not silent
            or any(row[k] is not False for k in ('quality_measured', 'isolation_evaluated',
                                                'production_ready', 'runtime_readiness_changed'))
            or type(row['recognized_words']) is not int or not 0 <= row['recognized_words'] <= 500):
        raise ValueError('invalid_smoke_result')
    perf = row['performance']
    if not isinstance(perf, dict) or set(perf) != {'model_load_seconds', 'decode_seconds', 'wall_seconds', 'peak_rss_bytes'}:
        raise ValueError('invalid_performance')
    if not all(_number(perf[k]) for k in ('model_load_seconds', 'decode_seconds', 'wall_seconds')):
        raise ValueError('invalid_performance')
    if perf['model_load_seconds'] + perf['decode_seconds'] > perf['wall_seconds'] + .1:
        raise ValueError('inconsistent_performance')
    rss = perf['peak_rss_bytes']
    if rss is not None and (type(rss) is not int or rss <= 0 or rss > 2**63-1):
        raise ValueError('invalid_rss')
    for kind in ('wall', 'decode'):
        factor = row[kind + '_real_time_factor']
        if not _number(factor) or not math.isclose(factor, perf[kind + '_seconds'] / row['audio_seconds'], rel_tol=1e-9, abs_tol=1e-9):
            raise ValueError('inconsistent_real_time_factor')
    if require_reference:
        score = row['reference_score']
        if (not isinstance(score, dict) or set(score) != {'reference_words', 'word_errors', 'word_error_rate'}
                or type(score['reference_words']) is not int or score['reference_words'] != REFERENCE_WORDS
                or type(score['word_errors']) is not int
                or not abs(REFERENCE_WORDS - row['recognized_words']) <= score['word_errors'] <= max(REFERENCE_WORDS, row['recognized_words'])
                or not _number(score['word_error_rate'])
                or not math.isclose(score['word_error_rate'], score['word_errors'] / REFERENCE_WORDS, rel_tol=1e-9, abs_tol=1e-9)):
            raise ValueError('invalid_reference_score')
    return row


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('fixtures')
    sub = p.add_subparsers(dest='backend', required=True)
    sub.add_parser('verify')
    for backend, keys in [('native', ('checkpoint', 'checkpoint-sha256', 'whisper-version')),
                          ('onnx', ('directory', 'manifest', 'manifest-sha256'))]:
        b = sub.add_parser(backend)
        b.add_argument('--score-reference', action='store_true')
        for key in keys:
            b.add_argument('--' + key, required=True)
    a = p.parse_args(argv)
    report = {'backend': a.backend, 'fixture_verified': False, 'cases': {},
              'quality_measured': False, 'production_ready': False}
    try:
        inputs = verified_inputs(a.fixtures)
        report['fixture_verified'] = True
    except (OSError, ValueError, wave.Error, EOFError):
        report['state'] = 'fixture_rejected'
        print(json.dumps(report, indent=2))
        return 3
    if a.backend == 'verify':
        report['state'] = 'fixtures_verified_no_inference'
        print(json.dumps(report, indent=2))
        return 0
    if a.backend == 'native':
        options = ['--checkpoint', a.checkpoint, '--checkpoint-sha256', a.checkpoint_sha256,
                   '--whisper-version', a.whisper_version]
        identity = 'whisper-cpu-v1-' + a.whisper_version + '-' + a.checkpoint_sha256
    else:
        options = ['--directory', a.directory, '--manifest', a.manifest,
                   '--manifest-sha256', a.manifest_sha256]
        identity = 'whisper-onnx-cpu-v1-' + a.manifest_sha256
    with tempfile.TemporaryDirectory(prefix='zoe-smoke-pair-') as temp:
        for name, raw in inputs.items():
            path = Path(temp) / name
            path.write_bytes(raw)
            command = [sys.executable, '-m', 'modules.ZoeVoiceGen.voxlock_asr_smoke', a.backend, str(path), *options]
            score_reference = a.score_reference and name == 'speech.wav'
            if score_reference:
                command.extend(['--reference-text', SPEECH_REFERENCE])
            try:
                with tempfile.TemporaryFile() as log:
                    run = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=log,
                                         stderr=subprocess.DEVNULL, timeout=65)
                    if run.returncode != 0:
                        raise ValueError('smoke_failed')
                    log.seek(0)
                    row = validate_report(log.read(MAX_REPORT + 1), identity, name,
                                          require_reference=score_reference)
                report['cases'][name] = {'state': 'completed', 'report': row}
            except (OSError, ValueError, TypeError, AttributeError, RecursionError, subprocess.TimeoutExpired):
                report['cases'][name] = {'state': 'blocked_or_failed'}
    complete = all(row['state'] == 'completed' for row in report['cases'].values())
    report['state'] = 'both_smokes_completed' if complete else 'smoke_pair_incomplete'
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if complete else 2


if __name__ == '__main__':
    raise SystemExit(main())
